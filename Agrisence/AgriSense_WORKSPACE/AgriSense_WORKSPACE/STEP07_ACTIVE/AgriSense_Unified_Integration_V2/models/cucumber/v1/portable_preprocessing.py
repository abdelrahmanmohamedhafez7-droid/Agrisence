
import math
import random
import numpy as np
import torch

from PIL import Image, ImageOps, ImageEnhance
from torchvision import transforms
from torchvision import transforms as T
from torchvision.transforms import functional as F

RN_IMG_SIZE = 224

class RNPadToSquare:
    def __call__(self, image):
        image = image.copy()
        image.thumbnail(
            (RN_IMG_SIZE, RN_IMG_SIZE),
            Image.Resampling.LANCZOS
        )

        canvas = Image.new(
            "RGB",
            (RN_IMG_SIZE, RN_IMG_SIZE),
            (128, 128, 128)
        )

        x = (RN_IMG_SIZE - image.width) // 2
        y = (RN_IMG_SIZE - image.height) // 2
        canvas.paste(image, (x, y))
        return canvas


def build_transform():
    return transforms.Compose([
        RNPadToSquare(),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485, 0.456, 0.406],
            std=[0.229, 0.224, 0.225]
        )
    ])
