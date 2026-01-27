# Mineru 2.7 version adaptation
# Copyright (c) Opendatalab. All rights reserved.
import asyncio
import gc
import json
import os
from pathlib import Path

from loguru import logger
from mineru.cli.common import aio_do_parse, read_fn
from mineru.utils.enum_class import BlockType, ContentType

MINERU_VLM_SERVER_URL = "http://127.0.0.1:30000"

BlockTypeMap = {
    BlockType.IMAGE: 'image',
    BlockType.TABLE: 'image',
    BlockType.IMAGE_BODY: 'image',
    BlockType.TABLE_BODY: 'image',
    BlockType.IMAGE_CAPTION: 'text',
    BlockType.TABLE_CAPTION: 'text',
    BlockType.IMAGE_FOOTNOTE: 'text',
    BlockType.TABLE_FOOTNOTE: 'text',
    BlockType.TEXT: 'text',
    BlockType.TITLE: 'text',
    BlockType.INTERLINE_EQUATION: 'text',
    BlockType.INDEX: 'text',
    BlockType.DISCARDED: 'text',
    BlockType.LIST: 'text',
    # New types in 2.7
    BlockType.CODE: 'text', 
    BlockType.CODE_BODY: 'text',
    BlockType.CODE_CAPTION: 'text',
    BlockType.ALGORITHM: 'text',
    BlockType.REF_TEXT: 'text',
    BlockType.PHONETIC: 'text',
    BlockType.HEADER: 'text',
    BlockType.FOOTER: 'text',
    BlockType.PAGE_NUMBER: 'text',
    BlockType.ASIDE_TEXT: 'text',
    BlockType.PAGE_FOOTNOTE: 'text',
}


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

    def __init__(self, output_root: str, backend: str = "vlm-sglang-client"):        
        self.backend = backend
        self.parse_method = "auto" if backend == "pipeline" else "vlm"
        self.server_url = MINERU_VLM_SERVER_URL
        # series_code 是 output_root ..../data/E2007010000/222005010361 的最后一级文件夹
        self.series_code = output_root.split("/")[-1]
        # ..../data/E2007010000/
        self.output_root = output_root.split(self.series_code)[0]

    async def extract(self, pdf_path: str):
        os.environ['MINERU_MODEL_SOURCE'] = "modelscope"
        # TODO: check how to use in 2.7
        # 2.7 library call strictly following 2.1 parameter settings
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
        if not os.path.exists(os.path.join(self.output_root, self.series_code, self.parse_method)):
            return False
        # TODO: check if the extraction is complete
        return os.listdir(os.path.join(self.output_root, self.series_code, self.parse_method)) != []

    async def get_bbox_json(self, output_file: str) -> list[dict]:
        middle_json_path = os.path.join(self.output_root, self.series_code, self.parse_method, f"{self.series_code}_middle.json")
        if not os.path.exists(middle_json_path):
            logger.info(f"No middle json file found at {middle_json_path}")
            return []

        with open(middle_json_path, "r") as f:
            middle_json = json.load(f)

        content_list_path = os.path.join(self.output_root, self.series_code, self.parse_method, f"{self.series_code}_content_list.json")
        with open(content_list_path, "r") as f:
            content_list = json.load(f)
        
        # Build content map to retrieve text/image path based on ID
        content_map = {}
        for item in content_list:
            item_id = str(item.get('id', ''))
            key = f"chunk_{item.get('page_idx')}_{item_id}"
            content = item.get('text', "")
            if not content:
                 content = item.get('img_path', "")
            content_map[key] = content

        output_json = []

        pdf_info = middle_json["pdf_info"]
        for idx, page in enumerate(pdf_info):
            # Logic strictly mirrored from 2.1 parse_page_to_content_list to ensure ID match
            import itertools
            seq_gen = itertools.count(1)  # Global sequence generator for the page
            dseq = 1  # Discarded block counter
            
            # Discarded blocks
            # access 'discarded_blocks' safely
            for dropped_bbox in page.get('discarded_blocks', []):
                # 2.7 has _has_meaningful_text check, but we can't easily replicate proper check here without internal functions
                # But since content_list generation skipped meaningless ones, if we include them here, they won't have content in map.
                # If the user's goal is to have bboxes for EVERYTHING, we include them.
                # Ideally we check if it produces an ID that exists in content_list? 
                # But 'discarded' usually implies not important content. 
                # Let's keep logic:
                
                content_id = f"D{dseq}"
                chunk_id = f"chunk_{idx}_{content_id}"
                
                # Only add if we want to include all discarded, 2.1 code included them.
                
                output_json.append({
                    "chunk_id": chunk_id,
                    "pdf_page": idx+1, # 2.1 code used idx+1 for pdf_page in discarded blocks
                    "bbox": dropped_bbox['bbox'],
                    "page_size": page["page_size"],
                    "chunk_type": BlockTypeMap.get(BlockType.DISCARDED, "text"),
                    "content": content_map.get(chunk_id, ""),
                })
                dseq += 1 

            # Page Layout List Construction
            page_layout_list = []
            
            # Sorting definition (Values must match what MinerU 2.7 uses internally if we want to match ID order)
            # In 2.7 vlm_middle_json_mkcontent.py:
            # table_sort = {CAPTION: 1, BODY: 2, FOOTNOTE: 3}
            # image_sort = {CAPTION: 1, BODY: 2, FOOTNOTE: 3}
            # This matches 2.1 code exactly.

            table_sort = {
                BlockType.TABLE_CAPTION: 1,
                BlockType.TABLE_BODY: 2,
                BlockType.TABLE_FOOTNOTE: 3,
            }
            
            image_sort = {
                BlockType.IMAGE_CAPTION: 1,
                BlockType.IMAGE_BODY: 2,
                BlockType.IMAGE_FOOTNOTE: 3,
            }

            for block in page.get("para_blocks", []):
                block_type = block["type"]
                
                # Standard Text-like blocks
                if block_type in [
                    BlockType.TEXT,
                    BlockType.TITLE,
                    BlockType.INTERLINE_EQUATION,
                    BlockType.LIST,
                    BlockType.INDEX,
                ]:
                    content_id = str(next(seq_gen))
                    bbox = block["bbox"]
                    page_layout_list.append((bbox, block["type"], content_id))
                    
                # Image Blocks
                elif block_type == BlockType.IMAGE:
                    # In 2.7 'blocks' key contains sub-blocks
                    sub_blocks = block.get("blocks", [])
                    sorted_blocks = sorted(sub_blocks, key=lambda b: image_sort.get(b["type"], 99))
                    for sub_block in sorted_blocks:
                        if sub_block["type"] == BlockType.IMAGE_CAPTION:
                            content_id = str(next(seq_gen))
                            bbox = sub_block["bbox"]
                            page_layout_list.append((bbox, sub_block["type"], content_id))
                        elif sub_block["type"] == BlockType.IMAGE_BODY:
                            content_id = str(next(seq_gen))
                            bbox = block["bbox"]  # Use MAIN block bbox for body
                            page_layout_list.append((bbox, block["type"], content_id))
                        elif sub_block["type"] == BlockType.IMAGE_FOOTNOTE:
                            content_id = str(next(seq_gen))
                            bbox = sub_block["bbox"]
                            page_layout_list.append((bbox, sub_block["type"], content_id))
                            
                # Table Blocks
                elif block_type == BlockType.TABLE:
                    sub_blocks = block.get("blocks", [])
                    sorted_blocks = sorted(sub_blocks, key=lambda b: table_sort.get(b["type"], 99))
                    
                    # 1. Caption
                    for sub_block in sorted_blocks:
                        if sub_block["type"] == BlockType.TABLE_CAPTION:
                            content_id = str(next(seq_gen))
                            bbox = sub_block["bbox"]
                            page_layout_list.append((bbox, sub_block["type"], content_id))
                    
                    # 2. Body
                    if _table_has_body(block):  
                        content_id = str(next(seq_gen))
                        bbox = block["bbox"]  # Use MAIN block bbox for body
                        page_layout_list.append((bbox, block["type"], content_id))
                    
                    # 3. Footnote
                    for sub_block in sorted_blocks:
                        if sub_block["type"] == BlockType.TABLE_FOOTNOTE:
                            content_id = str(next(seq_gen))
                            bbox = sub_block["bbox"]
                            page_layout_list.append((bbox, sub_block["type"], content_id))

            # Generate Output JSON entries
            for bbox, block_type, content_id in page_layout_list:
                chunk_id = f"chunk_{idx}_{content_id}"
                
                # BlockTypeMap lookup
                chunk_type_str = BlockTypeMap.get(block_type)
                # Fallback if type not in map (should not happen if map is complete)
                if chunk_type_str is None:
                    # Generic fallback
                    chunk_type_str = 'text'

                output_json.append({
                    "chunk_id": chunk_id,
                    "pdf_page": idx, # 2.1 code used 'idx' (0-based) for normal blocks
                    "bbox": bbox,
                    "page_size": page["page_size"],
                    "chunk_type": chunk_type_str,
                    "content": content_map.get(chunk_id, ""),
                })

        with open(output_file, "w") as f:
            json.dump(output_json, f, ensure_ascii=False, indent=4)

        del content_map
        del middle_json
        del content_list
        del pdf_info
        gc.collect()
        return output_json
    
    async def clear(self):
        dir_path = os.path.join(self.output_root, self.series_code, self.parse_method)
        if os.path.exists(dir_path):
            import shutil
            shutil.rmtree(dir_path)
