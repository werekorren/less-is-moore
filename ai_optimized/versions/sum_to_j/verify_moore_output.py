#!/usr/bin/env python3
import ast, sys
from collections import deque

if len(sys.argv) != 2:
    raise SystemExit(f"usage: {sys.argv[0]} solver-output.txt")
s = open(sys.argv[1], encoding='utf-8').read()
needle = 'matrix([\n'
pos = s.find(needle)
if pos < 0:
    raise SystemExit('no Sage matrix found')
expr = s[pos + len('matrix('):]
end = expr.rfind('])')
if end < 0:
    raise SystemExit('unterminated Sage matrix')
A = ast.literal_eval(expr[:end+1])
n = len(A)
if not n or any(len(r) != n for r in A):
    raise SystemExit('matrix is not square')
if any(x not in (0,1) for row in A for x in row):
    raise SystemExit("non-binary adjacency entry")
if any(A[i][i] for i in range(n)):
    raise SystemExit('self-loop detected')
if any(A[i][j] != A[j][i] for i in range(n) for j in range(n)):
    raise SystemExit('matrix is not symmetric')
deg = [sum(r) for r in A]
if len(set(deg)) != 1:
    raise SystemExit(f'not regular: degree range {min(deg)}..{max(deg)}')
k = deg[0]
if n != k*k + 1:
    raise SystemExit(f'wrong Moore order: n={n}, expected {k*k+1}')

nbr = [{j for j,x in enumerate(row) if x} for row in A]
for i in range(n):
    for j in range(i+1,n):
        if A[i][j] + len(nbr[i] & nbr[j]) != 1:
            raise SystemExit(f'not a unique path of length 1 or 2: {i},{j}')
girth = 10**9
for root in range(n):
    dist = [-1]*n; parent = [-1]*n
    dist[root] = 0; q = deque([root])
    while q:
        u = q.popleft()
        for v, edge in enumerate(A[u]):
            if not edge: continue
            if dist[v] < 0:
                dist[v] = dist[u] + 1; parent[v] = u; q.append(v)
            elif parent[u] != v:
                girth = min(girth, dist[u] + dist[v] + 1)
print(f'OK: n={n}, degree={k}, girth={girth}')
if girth < 5:
    raise SystemExit('girth is below 5')
