'''
@create_time: 2026/01/26 17:11
@author: xindi
@description: 
    Local usage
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
    # Use a demo output directory
    output_root = "/home/ubuntu/xdzheng/lib/mineru-modded/demo/output/any_string"
    os.makedirs(output_root, exist_ok=True)
    
    # Initialize service
    # backend="pipeline" / "hybrid-auto-engine" / "vlm-auto-engine"

    backends = ["pipeline", "hybrid-auto-engine", "vlm-auto-engine"]
    pdfs = ["demo1.pdf", "demo2.pdf", "demo3.pdf"]
    for backend in backends:
        for pdf in pdfs:
            service = PdfExtractService(output_root, backend=backend) 
            
            pdf_path = f"/home/ubuntu/xdzheng/lib/mineru-modded/demo/pdfs/{pdf}" 
            
            print(f"Testing extraction on {pdf_path}")

            try:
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
                import traceback
                traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
