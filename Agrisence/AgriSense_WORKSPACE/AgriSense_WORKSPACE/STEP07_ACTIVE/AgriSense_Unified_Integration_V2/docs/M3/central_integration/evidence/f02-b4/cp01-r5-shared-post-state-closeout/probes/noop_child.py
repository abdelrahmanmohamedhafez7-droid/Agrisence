"""A child that exits 0 without writing any post-state.

The launcher must synthesise the mandatory record, and that record must still be
bound to a certified database rather than trusting the child.
"""
import os
print('noop child ran, AGRISENSE_DB_PATH set:', bool(os.environ.get('AGRISENSE_DB_PATH')))
