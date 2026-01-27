'''
@create_time: 2026/01/26 17:11
@author: xindi
@description: 
    Test parallel extraction using vlm-http-client and hybrid-http-client.
    Figure out the pdfs page / second for each backend.
'''
import time
import os
import sys
import asyncio
from pathlib import Path

# Add mineru-modded to path
sys.path.append("/home/ubuntu/xdzheng/lib/mineru-modded")

# Mock dependencies that are likely outside the lib
class MockConfig:
    MINERU_VLM_SERVER_URL = "http://localhost:30000"

from pdf_extract_service import PdfExtractService

async def process_one(backend, pdf_name, base_output_dir, pdf_dir):
    start_time = time.time()
    try:
        pdf_path = os.path.join(pdf_dir, pdf_name)
        if not os.path.exists(pdf_path):
            print(f"PDF not found: {pdf_path}")
            return

        # Create a specific output directory for this combination
        output_root = os.path.join(base_output_dir, backend, os.path.splitext(pdf_name)[0])
        os.makedirs(output_root, exist_ok=True)

        print(f"START: {backend} | {pdf_name}")
        
        # Initialize service
        service = PdfExtractService(output_root, backend=backend)
        
        # 1. Run Extract
        await service.extract(pdf_path)
        print(f"DONE: Extraction successful for {pdf_name} ({backend})")
        
        # 2. Test get_bbox_json
        output_file = os.path.join(output_root, "bbox_output.json")
        bbox_res = await service.get_bbox_json(output_file)
        print(f"CHECK: {pdf_name} ({backend}) bbox records: {len(bbox_res)}")
        end_time = time.time()
        print(f"DONE: {pdf_name} ({backend}) cost: {end_time - start_time}")
        
    except Exception as e:
        print(f"FAILED: {backend} on {pdf_name}")
        import traceback
        traceback.print_exc()

async def main():
    root_dir = "/home/ubuntu/xdzheng/lib/mineru-modded/demo"
    pdf_dir = os.path.join(root_dir, "pdfs")
    base_output_dir = os.path.join(root_dir, "output/test_migration")
    
    pdfs = ["demo1.pdf", "demo2.pdf", "demo3.pdf", "demo4.pdf"]
    # backends = ["vlm-http-client", "hybrid-http-client"]
    # Recommended use new feat in 2.7.0 hybrid-http-client
    backends = ["hybrid-http-client"]
    
    # Create tasks for all combinations
    tasks = []
    for backend in backends:
        for pdf_name in pdfs:
            task = process_one(backend, pdf_name, base_output_dir, pdf_dir)
            tasks.append(task)
            
    # Run concurrently
    print(f"Starting {len(tasks)} tasks concurrently...")
    await asyncio.gather(*tasks)
    print("All tasks completed.")

if __name__ == "__main__":
    asyncio.run(main())
