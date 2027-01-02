"""Staged setup.py for a wheel with a native executable and no Python ABI."""
import os
from setuptools import Distribution, setup
from setuptools.command.bdist_wheel import bdist_wheel


class PlatformPackage(Distribution):
    def has_ext_modules(self):
        # Install under platlib even though Python communicates over stdio.
        return True


class CliWheel(bdist_wheel):
    def get_tag(self):
        return "py3", "none", os.environ["SPIDER_WHEEL_PLATFORM"]


setup(distclass=PlatformPackage, cmdclass={"bdist_wheel": CliWheel})
