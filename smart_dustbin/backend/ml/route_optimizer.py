"""
================================================================
 ml/route_optimizer.py — Dijkstra Route Optimizer
================================================================
 Algorithm : Dijkstra's Shortest Path (greedy TSP nearest-
             neighbour over weighted cost matrix)
 Cost fn   : (distance_norm + traffic + priority) / 3
 Distance  : Haversine great-circle formula
 Complexity: O(n²) greedy; O((V+E)logV) for dijkstra_shortest()
================================================================
"""
import heapq, math
from typing import List, Dict

class RouteOptimizer:

    DEPOT = {'bin_id':'DEPOT','location':'Municipal Depot',
             'lat':24.92641,'lon': 86.22134,'fill_pct':0}

    # ── optimize ─────────────────────────────
    def optimize(self, bins: List[Dict]) -> Dict:
        """
        Returns optimal truck route starting/ending at depot.
        bins: list of {bin_id, location, lat, lon, fill_pct}
        """
        if not bins:
            return {'route':[],'distance_km':0,'steps':[]}

        nodes = [self.DEPOT] + bins
        n     = len(nodes)
        graph = self._cost_matrix(nodes)

        # Greedy nearest-neighbour from depot (index 0)
        visited, order = [False]*n, [0]
        visited[0] = True
        for _ in range(n-1):
            last = order[-1]
            nxt  = min((j for j in range(n) if not visited[j]),
                       key=lambda j: graph[last][j], default=-1)
            if nxt < 0: break
            visited[nxt] = True
            order.append(nxt)

        # Build output
        route, steps, total = [], [], 0.0
        for i, idx in enumerate(order):
            nd = nodes[idx]
            route.append({'order':i+1,'bin_id':nd['bin_id'],
                          'location':nd['location'],'lat':nd['lat'],
                          'lon':nd['lon'],'fill_pct':nd.get('fill_pct',0)})
            if i > 0:
                prev = nodes[order[i-1]]
                d    = self._haversine(prev['lat'],prev['lon'],nd['lat'],nd['lon'])
                total += d
                steps.append({'from':prev['location'],'to':nd['location'],
                               'distance_km':round(d,3)})

        return {'route':route,'distance_km':round(total,2),'steps':steps}

    # ── dijkstra_shortest (standard) ─────────
    def dijkstra_shortest(self, graph: Dict, source: str) -> Dict:
        """
        Standard Dijkstra on adjacency dict.
        graph = {node: [(weight, neighbour), ...]}
        Returns {node: min_cost}
        """
        dist = {n: float('inf') for n in graph}
        dist[source] = 0
        pq = [(0, source)]
        while pq:
            cost, u = heapq.heappop(pq)
            if cost > dist[u]: continue
            for w, v in graph.get(u, []):
                nc = dist[u] + w
                if nc < dist[v]:
                    dist[v] = nc
                    heapq.heappush(pq, (nc, v))
        return dist

    # ── helpers ──────────────────────────────
    def _cost_matrix(self, nodes):
        n = len(nodes)
        M = [[0.0]*n for _ in range(n)]
        for i in range(n):
            for j in range(n):
                if i != j:
                    M[i][j] = self._cost(nodes[i], nodes[j])
        return M

    def _cost(self, a, b):
        """
        Cost = (distance_norm + traffic + priority) / 3
        Fuller bins get LOWER cost so they're visited sooner.
        """
        dist_norm = min(self._haversine(a['lat'],a['lon'],b['lat'],b['lon'])/10.0, 1.0)
        fill_b    = b.get('fill_pct', 50)
        priority  = 1.0 - fill_b / 200.0    # 0.5 (100% full) → 1.0 (0% full)
        import datetime
        h = datetime.datetime.now().hour
        traffic = 0.7 if (8<=h<=10 or 17<=h<=19) else 0.4
        return (dist_norm + traffic + priority) / 3.0

    @staticmethod
    def _haversine(lat1, lon1, lat2, lon2):
        R = 6371.0
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
        a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
        return R * 2 * math.asin(math.sqrt(a))
