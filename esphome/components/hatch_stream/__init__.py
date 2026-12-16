"""Apply the two Hatch stream fixes to private copies in the IDF build tree."""
from pathlib import Path

import esphome.codegen as cg
import esphome.config_validation as cv

DEPENDENCIES = ["esp32", "wifi", "sendspin"]
CONFIG_SCHEMA = cv.Schema({})


async def to_code(config):
    cg.add_cmake_arg("CMAKE_PROJECT_INCLUDE", Path(__file__).with_name("stream.cmake").resolve().as_posix())
