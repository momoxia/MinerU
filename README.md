# Depoloy

``` bash
docker compose -f mineru-modded/docker/compose.yml --profile api up -d
```

## Configuration

### Environment Variables

- `MINERU_TABLE_MERGE_ENABLE`: Set to `false` to disable cross-page table merging. This is important for layout tracking tasks to ensure table blocks correspond 1:1 with their original page location and screenshots. Default is `true`.