# MinerU Modified

A fork of [MinerU](https://github.com/opendatalab/MinerU) with enhanced content ordering to ensure chunk order matches PDF layout.

## Introduction

This modified version ensures **content list chunk order is consistent with PDF layout order**. The key improvement is that extracted content blocks are ordered by their physical position on the page (top-to-bottom, left-to-right), making it easier to reconstruct document structure for downstream tasks.

## Content List Data Structure

The extraction output is saved as `*_content_list.json`. Each item in the list has the following structure:

```json
{
    "type": "text",           // Content type: "text", "image", "table"
    "text": "...",            // Text content (for type="text")
    "text_level": 1,          // Heading level: 1=h1, 2=h2, 3=h3 (optional)
    "bbox": [x0, y0, x1, y1], // Bounding box coordinates
    "page_idx": 0,            // Page index (0-based)
    "id": 1,                  // Sequential content ID consistent with pdf layout order

    // Image-specific fields (for type="image"):
    "img_path": "images/xxx.jpg",
    "image_caption": [],
    "image_footnote": []
}
```

### ID Conventions

- **Numeric IDs** (1, 2, 3...): Main content blocks, ordered by layout position
- **D-prefixed IDs** ("D1", "D2"...): Discarded/auxiliary blocks (headers, footers, page numbers, etc.)

## Deploy

```bash
docker compose -f docker/compose.yml --profile api up -d
```

## Configuration

### Environment Variables

- `MINERU_TABLE_MERGE_ENABLE`: Set to `false` to disable cross-page table merging. This is important for layout tracking tasks to ensure table blocks correspond 1:1 with their original page location and screenshots. Default is `true`.
