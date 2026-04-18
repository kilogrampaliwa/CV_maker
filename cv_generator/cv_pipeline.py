"""
CVPipeline — thin compatibility shim.

The primary CV generator is now generate_cvs.py.
This module is kept so that `from cv_generator import CVPipeline` still works
if referenced from legacy code, but it now delegates directly to
CategoryCVGenerator + HTMLRenderer + LaTeXRenderer.

For normal use run:  python generate_cvs.py
"""

import logging

logger = logging.getLogger("cv_pipeline")

# Expose the real generators for any code that imports from here
from .category_cv import CategoryCVGenerator
from .html_renderer import HTMLRenderer
from .latex_renderer import LaTeXRenderer
from .cv_standards import check_cv_online_standards

# Legacy alias — kept for backwards-compat imports
CVPipeline = None  # use CategoryCVGenerator directly
