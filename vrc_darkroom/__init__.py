"""VRC-Darkroom: Automatic VRChat photo color-grading and folder watcher."""

from .config import OptimizerConfig, load_config, save_config
from .engine import AVAILABLE_STYLES, VALID_EXTENSIONS, ImageOptimizer
from .watcher import VRChatPhotoWatcher

__version__ = "1.1.1"

__all__ = [
    "__version__",
    "AVAILABLE_STYLES",
    "VALID_EXTENSIONS",
    "OptimizerConfig",
    "ImageOptimizer",
    "VRChatPhotoWatcher",
    "load_config",
    "save_config",
]
