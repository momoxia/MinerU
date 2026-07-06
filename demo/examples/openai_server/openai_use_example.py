import asyncio
import gc
import io
import json
import os
from pathlib import Path

from loguru import logger

from mineru.cli.common import aio_do_parse, read_fn

MINERU_VLM_SERVER_URL = os.getenv("MINERU_VLM_SERVER_URL", "http://127.0.0.1:30000")
MINERU_OUTPUT_PATH = "vlm" # 

class BlockType:
    IMAGE = 'image'
    TABLE = 'table'
    IMAGE_BODY = 'image_body'
    TABLE_BODY = 'table_body'
    IMAGE_CAPTION = 'image_caption'
    TABLE_CAPTION = 'table_caption'
    IMAGE_FOOTNOTE = 'image_footnote'
    TABLE_FOOTNOTE = 'table_footnote'
    TEXT = 'text'
    TITLE = 'title'
    INTERLINE_EQUATION = 'interline_equation'
    LIST = 'list'
    INDEX = 'index'
    DISCARDED = 'discarded'

    # Added in vlm 2.5
    CODE = "code"
    CODE_BODY = "code_body"
    CODE_CAPTION = "code_caption"
    ALGORITHM = "algorithm"
    REF_TEXT = "ref_text"
    PHONETIC = "phonetic"
    HEADER = "header"
    FOOTER = "footer"
    PAGE_NUMBER = "page_number"
    ASIDE_TEXT = "aside_text"
    PAGE_FOOTNOTE = "page_footnote"

class ContentType:
    IMAGE = 'image'
    TABLE = 'table'
    TEXT = 'text'
    INTERLINE_EQUATION = 'interline_equation'
    INLINE_EQUATION = 'inline_equation'
    EQUATION = 'equation'
    CODE = 'code'


os.environ["TOKENIZERS_PARALLELISM"] = "false"


def _table_has_body(tbl) -> bool:
    """TableBody 是否包含 html/latex 或截图"""
    # Adapted for 2.7 structure compatibility checks
    if "blocks" not in tbl:
        return False

    for sub in tbl["blocks"]:
        if sub["type"] != BlockType.TABLE_BODY:
            continue
        # In 2.7, blocks might have 'lines'
        if "lines" in sub:
            for ln in sub["lines"]:
                for sp in ln["spans"]:
                    if sp["type"] != ContentType.TABLE:
                        continue
                    if sp.get("html") or sp.get("latex") or sp.get("image_path"):
                        return True
    return False


class PdfExtractService:

    def __init__(self, output_root: str, backend: str = "vlm-http-client"):
        self.backend = backend
        self.parse_method = "auto" if backend == "pipeline" else "vlm"
        self.server_url = MINERU_VLM_SERVER_URL
        # series_code 是 output_root ..../data/E2007010000/222005010361 的最后一级文件夹
        self.series_code = output_root.split("/")[-1]
        # ..../data/E2007010000/
        self.output_root = output_root.split(self.series_code)[0]

    async def extract(self, pdf_path: str):
        os.environ['MINERU_MODEL_SOURCE'] = "modelscope"
        await aio_do_parse(
            output_dir=self.output_root,
            pdf_file_names=[Path(pdf_path).stem],
            pdf_bytes_list=[read_fn(Path(pdf_path))],
            p_lang_list=["ch", "en", "ja"],
            backend=self.backend,
            parse_method=self.parse_method,
            server_url=self.server_url,
            table_enable=False,
            formula_enable=False,
        )

    async def already_extracted(self):
        if not os.path.exists(os.path.join(self.output_root, self.series_code, MINERU_OUTPUT_PATH)):
            return False
        return os.listdir(os.path.join(self.output_root, self.series_code, MINERU_OUTPUT_PATH)) != []

    async def get_bbox_json(self, output_file: str) -> list[dict]:
        """Per-chunk spatial index: where each MinerU chunk sits on its page.

        Output: one dict per content_list.json chunk, with the exact same
        schema the previous implementation produced —
            chunk_id   : "chunk_{page}_{id}", the join key shared with the RAG
                         chunks / document tree; MUST equal MinerU's own id
            pdf_page   : 0-based page index
            bbox       : raw page-coordinate rectangle [x0, y0, x1, y1] (ints)
            page_size  : [width, height]
            chunk_type : "image" for visual blocks, else "text"
            content    : text, or image path

        MinerU 3.1.x already emits content_list.json as the layout-ordered,
        id-aligned list: id N is layout slot N, and composite caption/body/
        footnote sub-blocks are each their own entry. id / page_idx / type /
        content are taken straight from it, so chunk_id is guaranteed to match
        MinerU. (The previous version re-derived the id by replaying MinerU
        2.1 internals — sorted sub-blocks, no chart/code, table-body gating —
        which drifted out of sync with 3.1.x and silently mis-paired content.)

        bbox is the one field content_list.json only carries normalized to
        1000, so raw page-pixel bboxes are flattened from middle.json
        para_blocks (same per-page slot order) and zipped with the
        content_list entries. A per-page slot-count guard falls back to
        de-normalizing the content_list bbox if the two ever diverge.
        """
        base_dir = os.path.join(self.output_root, self.series_code, MINERU_OUTPUT_PATH)
        content_list_path = os.path.join(base_dir, f"{self.series_code}_content_list.json")
        middle_json_path = os.path.join(base_dir, f"{self.series_code}_middle.json")

        if not os.path.exists(content_list_path):
            logger.info(f"No content_list json file found at {content_list_path}")
            return []
        with open(content_list_path, "r") as f:
            content_list = json.load(f)

        # Raw per-page slot bboxes, flattened from middle.json para_blocks.
        # Mirrors MinerU's layout traversal: para_blocks in order; a composite
        # block (image/table/chart/code) expands to one slot per sub-block,
        # the body slot carrying the parent bbox; cross_page sub-blocks skipped.
        composite_types = {"image", "table", "chart", "code"}
        body_types = {"image_body", "table_body", "chart_body", "code_body"}
        raw_bboxes = {}
        page_sizes = {}
        if os.path.exists(middle_json_path):
            with open(middle_json_path, "r") as f:
                middle_json = json.load(f)
            for idx, page in enumerate(middle_json.get("pdf_info", [])):
                ps = page.get("page_size")
                page_sizes[idx] = [int(round(v)) for v in ps] if ps else None
                slots = []
                for blk in page.get("para_blocks", []):
                    if blk.get("type") in composite_types:
                        for sub in blk.get("blocks", []):
                            if sub.get("cross_page", False):
                                continue
                            if sub.get("type") in body_types:
                                slots.append(blk.get("bbox"))
                            else:
                                slots.append(sub.get("bbox"))
                    else:
                        slots.append(blk.get("bbox"))
                raw_bboxes[idx] = slots
            del middle_json

        # content_list.json "type" -> _bbox.json chunk_type (Literal text/image)
        chunk_type_map = {
            "text": "text",
            "title": "text",
            "image": "image",
            "table": "image",
            "chart": "image",
            "seal": "image",
            "equation": "text",
            "interline_equation": "text",
            "code": "text",
            "discarded": "text",
        }

        def _int_bbox(bbox):
            if not bbox or len(bbox) != 4:
                return None
            return [int(round(v)) for v in bbox]

        def _denormalize(norm_bbox, page_size):
            if not norm_bbox or len(norm_bbox) != 4 or not page_size:
                return None
            pw, ph = page_size
            return [
                int(round(norm_bbox[0] * pw / 1000)),
                int(round(norm_bbox[1] * ph / 1000)),
                int(round(norm_bbox[2] * pw / 1000)),
                int(round(norm_bbox[3] * ph / 1000)),
            ]

        # Numeric-id chunk count per page, to guard the raw-bbox zip.
        numeric_count = {}
        for item in content_list:
            cid = item.get("id")
            if isinstance(cid, str) and cid.startswith("D"):
                continue
            page_idx = item.get("page_idx", 0)
            numeric_count[page_idx] = numeric_count.get(page_idx, 0) + 1

        output_json = []
        slot_cursor = {}  # page_idx -> next numeric-slot index
        for item in content_list:
            page_idx = item.get("page_idx", 0)
            content_id = item.get("id")
            chunk_id = f"chunk_{page_idx}_{content_id}"
            page_size = page_sizes.get(page_idx)
            is_discarded = isinstance(content_id, str) and content_id.startswith("D")

            bbox = None
            if not is_discarded:
                cursor = slot_cursor.get(page_idx, 0)
                slot_cursor[page_idx] = cursor + 1
                page_slots = raw_bboxes.get(page_idx)
                # Use the exact raw bbox only when the per-page slot count
                # matches the content_list numeric-chunk count 1:1.
                if (page_slots is not None and len(page_slots) == numeric_count.get(page_idx, 0)
                        and cursor < len(page_slots)):
                    bbox = _int_bbox(page_slots[cursor])
            if bbox is None:
                # discarded chunk, or the slot-count guard tripped
                bbox = _denormalize(item.get("bbox"), page_size)
            if bbox is None:
                logger.warning(f"Skipping chunk {chunk_id}: no usable bbox")
                continue

            content = item.get("text", "") or item.get("img_path", "")

            output_json.append({
                "chunk_id": chunk_id,
                "pdf_page": page_idx,
                "bbox": bbox,
                "page_size": page_size,
                "chunk_type": chunk_type_map.get(item.get("type"), "text"),
                "content": content,
            })

        with open(output_file, "w") as f:
            json.dump(output_json, f, ensure_ascii=False, indent=4)

        del content_list
        gc.collect()
        return output_json

    async def clear(self):
        dir_path = os.path.join(self.output_root, self.series_code, MINERU_OUTPUT_PATH)
        if os.path.exists(dir_path):
            import shutil
            shutil.rmtree(dir_path)
