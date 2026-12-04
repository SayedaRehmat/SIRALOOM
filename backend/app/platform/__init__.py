"""SIRALOOM platform kernel: module contract, licensing and installation identity."""
import os

PLATFORM_NAME = "SIRALOOM"
# Release builds stamp the exact release into the images (SIRALOOM_RELEASE build
# argument), so every API response, CLI banner and report names the version that
# is actually running. Source checkouts fall back to the development line.
_SOURCE_VERSION = "1.0.0-dev"
PLATFORM_VERSION = os.environ.get("SIRALOOM_RELEASE", "").strip() or _SOURCE_VERSION
