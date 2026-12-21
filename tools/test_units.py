"""Run the unit suite without importing browser or benchmark entry points."""
from pathlib import Path
import sys
import unittest

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    modules = ['test_agent', 'test_content', 'test_course_weights', 'test_fusion',
               'test_generation', 'test_meaning', 'test_notes42', 'test_offline4',
               'test_stages', 'test_upgrade','test_connect']
    suite = unittest.defaultTestLoader.loadTestsFromNames(modules)
    result = unittest.TextTestRunner().run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
