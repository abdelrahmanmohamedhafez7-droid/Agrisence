"""Replay real model execution with a synthetic image (software smoke only).
Or provide --image actual photo for a normal inference run.
"""
from argparse import ArgumentParser
from PIL import Image
import json
import time
from pathlib import Path
from agrisense.adapters import predict, ModelUnavailable
from agrisense.images import read_upload
from agrisense.registry import select_model


def main():
    p=ArgumentParser()
    p.add_argument('--crop',choices=['tomato','cucumber'],required=True)
    p.add_argument('--image',type=Path,help='Optional real input photo')
    p.add_argument('--version',default=None)
    args=p.parse_args()
    if args.image is None:
        image=Image.new('RGB',(1024,768),(80,130,80))
        print('WARNING: Synthetic solid-color image; verifies software execution only, NOT prediction accuracy or health.',flush=True)
    else:
        image,_=read_upload(args.image.read_bytes())
    start=time.perf_counter()
    try:
        select_model(args.crop,args.version)
        out=predict(args.crop,image,args.version)
    except (ModelUnavailable,RuntimeError,ValueError) as exc:
        p.exit(2,f'ERROR: {exc}\n')
    print(json.dumps({'prediction':out,'elapsed_s':round(time.perf_counter()-start,2)},indent=2))

if __name__=='__main__':main()
