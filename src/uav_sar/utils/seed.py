"""Cố định random seed để thí nghiệm tái lập được."""
import random
import numpy as np


def make_rng(seed):
    """Trả về Generator riêng cho từng module (tránh dùng random toàn cục)."""
    random.seed(seed)
    return np.random.default_rng(seed)
