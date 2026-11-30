import json, sys, random, collections
j = json.load(open(sys.argv[1], encoding='utf-8-sig'))
print('inkVersion', j.get('inkVersion'))
texts = []      # (text, in_tag)
def walk(x):
    if isinstance(x, list):
        in_tag = False
        for y in x:
            if y == '#': in_tag = True; continue
            if y == '/#': in_tag = False; continue
            if isinstance(y, str) and y.startswith('^'):
                texts.append((y[1:], in_tag))
            else:
                walk(y)
    elif isinstance(x, dict):
        for k, v in x.items():
            walk(v)
walk(j)
body = [t for t, tag in texts if not tag and t.strip()]
tags = [t for t, tag in texts if tag and t.strip()]
ub = set(body)
print('dialogue/narration fragments:', len(body), 'unique:', len(ub))
print('words (unique fragments):', sum(len(t.split()) for t in ub), ' chars:', sum(len(t) for t in ub))
print('tag fragments:', len(tags), 'unique:', len(set(tags)))
tag_heads = collections.Counter(t.split()[0].split(':')[0] for t in tags if t.split())
print('top tag kinds:', tag_heads.most_common(40))
random.seed(3)
print('--- sample body')
for t in random.sample(sorted(ub), 30): print(' ', repr(t[:150]))
print('--- sample tags')
for t in random.sample(sorted(set(tags)), 30): print(' ', repr(t[:150]))
