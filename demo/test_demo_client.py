'''
@create_time: 2026/01/26 17:11
@author: xindi
@description: 
    In order to achieve parallel extraction, 
    using new feature vlm-http-client and hybrid-http-client to extract pdfs.
'''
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

async def main():
    root_dir = "/home/ubuntu/xdzheng/lib/mineru-modded/demo"
    pdf_dir = os.path.join(root_dir, "pdfs")
    base_output_dir = os.path.join(root_dir, "output/test_migration")
    
    pdfs = ["demo1.pdf", "demo2.pdf", "demo3.pdf"]
    backends = ["vlm-http-client", "hybrid-http-client"]
    
    for backend in backends:
        for pdf_name in pdfs:
            pdf_path = os.path.join(pdf_dir, pdf_name)
            if not os.path.exists(pdf_path):
                print(f"PDF not found: {pdf_path}")
                continue
            print(f"\n{'='*50}")
            print(f"Testing Backend: {backend} | PDF: {pdf_name}")
            print(f"{'='*50}")
            
            # Create a specific output directory for this combination
            output_root = os.path.join(base_output_dir, backend, os.path.splitext(pdf_name)[0])
            os.makedirs(output_root, exist_ok=True)
            
            try:
                # Initialize service for each iteration
                service = PdfExtractService(output_root, backend=backend)
                
                # 1. Run Extract
                await service.extract(pdf_path)
                print("Extraction successful")
                
                # 2. Test get_bbox_json
                output_file = os.path.join(output_root, "bbox_output.json")
                bbox_res = await service.get_bbox_json(output_file)
                print(f"get_bbox_json successful, records: {len(bbox_res)}")
                
                if len(bbox_res) > 0:
                    print(f"Sample First Record: {bbox_res[0]}")
                    
            except Exception as e:
                print(f"FAILED: {backend} on {pdf_name}")
                import traceback
                traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
