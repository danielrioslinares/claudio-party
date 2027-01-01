"""Intermediario UDP para pruebas: añade retraso, variación y pérdidas."""
import socket, select, time, heapq, random, sys
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(('127.0.0.1', 47900)); up = {}; q = []; k = 0; end = time.time() + float(sys.argv[1])
while time.time() < end:
    for r in select.select([s, *up.values()], [], [], .002)[0]:
        d, a = r.recvfrom(65535)
        if random.random() < float(sys.argv[2]): continue
        if r is s:
            if a not in up: up[a] = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); up[a].bind(('127.0.0.1', 0))
            o, t = up[a], ('127.0.0.1', 47800)
        else: o, t = s, next(c for c, u in up.items() if u is r)
        k += 1; heapq.heappush(q, (time.time() + .04 + random.random() * .015, k, o, t, d))
    while q and q[0][0] < time.time(): _, _, o, t, d = heapq.heappop(q); o.sendto(d, t)
