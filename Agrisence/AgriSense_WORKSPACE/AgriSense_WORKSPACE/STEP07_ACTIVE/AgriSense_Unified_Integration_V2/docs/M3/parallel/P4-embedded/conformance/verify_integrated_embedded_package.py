#!/usr/bin/env python3
import sys,importlib.util
sys.dont_write_bytecode=True
from pathlib import Path
p=Path(__file__).resolve().parent/'integration_reference/suite.py'
s=importlib.util.spec_from_file_location('cp06_suite',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
if __name__=='__main__':sys.exit(m.cli('composition'))
