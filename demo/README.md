
mineru-modded/
├── demo/
│   ├── test_demo.py
│   ├── test_demo_asyn.py
│   ├── pdfs/
│   │   ├── demo1.pdf
│   │   ├── demo2.pdf
│   │   └── demo3.pdf
│   └── output/
│       ├── test_migration/
│       │   ├── pipeline/
│       │   │   ├── demo1/
│       │   │   │   ├── auto/
│       │   │   │   │   ├── demo1_middle.json
│       │   │   │   │   ├── demo1_content_list.json
│       │   │   │   │   └── ...
│       │   │   │   └── ...
│       │   │   └── ...
│       │   ├── hybrid-auto-engine/
│       │   │   ├── demo1/
│       │   │   │   ├── auto/
│       │   │   │   │   ├── demo1_middle.json
│       │   │   │   │   ├── demo1_content_list.json
│       │   │   │   │   └── ...
│       │   │   │   └── ...
│       │   │   └── ...
│       │   └── vlm-auto-engine/
│       │       ├── demo1/
│       │       │   ├── auto/
│       │       │   │   ├── demo1_middle.json
│       │       │   │   ├── demo1_content_list.json
│       │       │   │   └── ...
│       │       │   └── ...
│       │       └── ...
│       └── ...
└── ...

pdf_extract_service.py
使用包装

test_demo.py
同步调用, 只包含传统的三种backend， “pipeline”, “hybrid-auto-engine”, “vlm-auto-engine”

test_http_client.py
同步调用两种新的backend， “vlm-http-client”, “hybrid-http-client”

test_demo_asyn.py
异步调用