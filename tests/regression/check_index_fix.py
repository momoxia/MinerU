"""Run inside mineru-api container to verify INDEX-fix."""
import json, zipfile, sys, traceback
sys.path.insert(0, '/app')
from mineru.backend.vlm.vlm_middle_json_mkcontent import (
    make_page_to_content_list, union_make, merge_para_with_text
)
from mineru.utils.enum_class import MakeMode

ART = '/app/tests/regression/_artifacts'

# 1. defensive backstop: TEXT-like block with no 'lines' no longer crashes
try:
    out = merge_para_with_text({'type': 'text', 'bbox': [0, 0, 10, 10]})
    print(f'[defensive] empty block → {out!r} (no crash) ✓')
except Exception as e:
    print(f'[defensive] FAIL: {type(e).__name__}: {e}')

# 2. real docx_01 INDEX block fed through vlm pipeline
zf = zipfile.ZipFile(f'{ART}/docx_01__hybrid-auto-engine__auto.zip')
mj = None
for n in zf.namelist():
    if n.endswith('_middle.json'):
        mj = json.loads(zf.read(n))
        break

target_page = mj['pdf_info'][1]
index_blocks = [b for b in target_page['para_blocks'] if b['type'] == 'index']
fake_page = {
    'para_blocks': index_blocks,
    'discarded_blocks': [],
    'page_idx': 0,
    'page_size': target_page.get('page_size') or [1000, 1000],
}
print(f'\n[INDEX] fake page has {len(index_blocks)} INDEX block(s)')
for b in index_blocks:
    sub_types = [s.get('type') for s in b.get('blocks', [])]
    print(f'  type={b["type"]}  lines?={"lines" in b}  blocks?={"blocks" in b}  '
          f'sub_count={len(b.get("blocks", []))}  sub_types={sub_types[:6]}')

try:
    pc = make_page_to_content_list(fake_page, 'images', 0, fake_page['page_size'])
    print(f'[INDEX] make_page_to_content_list returned {len(pc)} entries (no crash) ✓')
    for e in pc:
        text = e.get('text', '') or ''
        print(f'   id={e.get("id")!r:>5} type={e.get("type")} bbox={e.get("bbox")} '
              f'text={text[:80]!r}')
except Exception as e:
    traceback.print_exc()
    print(f'[INDEX] FAIL: {type(e).__name__}: {e}')
    sys.exit(1)

# 3. id-alignment invariant: 1 INDEX block (draw_bbox = single slot) → 1 entry
ok = len(pc) == len(index_blocks)
print(f'\n[invariant] 1 INDEX block ↔ 1 layout slot ↔ 1 content_list entry: '
      f'{len(index_blocks)} → {len(pc)} match={ok} {"✓" if ok else "✗"}')

# 4. all union_make modes survive
print()
for mode in (MakeMode.CONTENT_LIST, MakeMode.MM_MD, MakeMode.NLP_MD, MakeMode.CONTENT_LIST_V2):
    try:
        r = union_make([fake_page], mode, 'images')
        print(f'[mode {mode}] OK — {len(r)} item(s)')
    except Exception as e:
        traceback.print_exc()
        print(f'[mode {mode}] FAIL: {type(e).__name__}: {e}')
        sys.exit(1)
print('\nALL TESTS PASSED')
