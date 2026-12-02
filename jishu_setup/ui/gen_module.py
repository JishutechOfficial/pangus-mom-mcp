import json, re, sys
sys.path.insert(0, sys.argv[2] if len(sys.argv) > 2 else '..')
from jishu_setup import spec
p = sys.argv[1] if len(sys.argv) > 1 else 'public/src/pages/mcp-setup.js'
s = open(p, encoding='utf-8').read()
s = re.sub(r'/\*SPEC\*/.*?/\*END\*/', lambda m: '/*SPEC*/' + json.dumps(spec.PRODUCTS, ensure_ascii=False) + '/*END*/', s, flags=re.S)
open(p, 'w', encoding='utf-8').write(s)
