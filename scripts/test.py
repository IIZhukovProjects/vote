from pathlib import Path
import sys
import pytest
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'services/backend/src'),str(root/'services/backend')]
raise SystemExit(pytest.main(['-q','-p','no:cacheprovider',str(root/'test')]))
