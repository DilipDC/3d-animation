import argparse,os
from dotenv import load_dotenv
from .server import mcp,make_http_app
def main():
 load_dotenv()
 p=argparse.ArgumentParser(); p.add_argument("--transport",choices=["stdio","http"],default=os.getenv("MCP_TRANSPORT","stdio")); a=p.parse_args()
 if a.transport=="stdio": mcp.run(transport="stdio")
 else:
  import uvicorn
  uvicorn.run(make_http_app(),host=os.getenv("HOST","0.0.0.0"),port=int(os.getenv("PORT","10000")))
if __name__=="__main__": main()
