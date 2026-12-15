#!/usr/bin/env python3
"""Run the 15 individually named negative controls and 3 causal controls."""
from __future__ import annotations
import argparse,sys,time,unittest,xml.etree.ElementTree as ET
from pathlib import Path

def flatten(suite):
    for item in suite:
        if isinstance(item,unittest.TestSuite): yield from flatten(item)
        else: yield item

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--tests',type=Path,required=True);parser.add_argument('--junit',type=Path,required=True);a=parser.parse_args()
    tests=a.tests.resolve();sys.path.insert(0,str(tests));suite=unittest.defaultTestLoader.discover(str(tests),pattern='test_directive10_controls.py',top_level_dir=str(tests));cases=list(flatten(suite))
    if len(cases)!=18: print(f'ERROR: expected 18 individually named controls, got {len(cases)}',file=sys.stderr);return 2
    print('COLLECTED_NODE_IDS_BEGIN');[print(t.id()) for t in cases];print('COLLECTED_NODE_IDS_END')
    started=time.monotonic();result=unittest.TextTestRunner(stream=sys.stdout,verbosity=2).run(suite);elapsed=time.monotonic()-started
    failures=dict(result.failures);errors=dict(result.errors);skips=dict(result.skipped);root=ET.Element('testsuites');group=ET.SubElement(root,'testsuite',{'name':'p8_directive10_negative_and_causal_controls','tests':str(len(cases)),'failures':str(len(failures)),'errors':str(len(errors)),'skipped':str(len(skips)),'time':f'{elapsed:.6f}'})
    for test in cases:
      case=ET.SubElement(group,'testcase',{'classname':test.__class__.__module__+'.'+test.__class__.__name__,'name':test.id(),'time':'0'})
      if test in failures:ET.SubElement(case,'failure',{'message':'assertion failure'}).text=failures[test]
      elif test in errors:ET.SubElement(case,'error',{'message':'test error'}).text=errors[test]
      elif test in skips:ET.SubElement(case,'skipped',{'message':skips[test]})
    a.junit.parent.mkdir(parents=True,exist_ok=True);ET.indent(root,space='  ');ET.ElementTree(root).write(a.junit,encoding='utf-8',xml_declaration=True)
    passed=result.testsRun-len(failures)-len(errors)-len(skips);print(f'JUNIT_XML={a.junit}');print(f'COLLECTED={len(cases)} PASSED={passed} FAILED={len(failures)+len(errors)} SKIPPED={len(skips)}');return 0 if result.wasSuccessful() else 1
if __name__=='__main__':raise SystemExit(main())
