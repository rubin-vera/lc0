#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <random>
#include <vector>
#include <cassert>

namespace {
#include "wave.inc"
}
int main() {
  std::mt19937 gen(12345);
  int feasible = 0;
  for (int run=0; run<20000; ++run) {
    const int size = run%32+1;
    const int budget = run%17==0 ? 1024 : int(gen()%97)+1;
    std::vector<WaveEdge> edges(size);
    std::vector<int> check(size);
    int capacity = 0;
    for (auto& e: edges) {
      e.q = run%13==0 ? 0.0 : (int(gen()%2001)-1000)/1000.0;
      e.u = run%7==0 ? 0.0 : (gen()%5000)/333.0;
      e.n = int(gen()%3000);
      e.cap = run%5==0 ? budget : int(gen()%20);
      if (run%43==0) e.cap=0;
      capacity += e.cap;
    }
    bool ok = AllocateWave(edges.data(),size,budget);
    assert(ok == (capacity>=budget));
    if (!ok) continue;
    ++feasible;
    for (int j=0;j<budget;++j) {
      double best=-1e20;
      int index=-1;
      for(int i=0;i<size;++i) {
        auto e=edges[i];
        if (check[i]>=e.cap) continue;
        double marginal=e.q+e.u/(1.0+e.n+check[i]);
        if (marginal>best) {best=marginal;index=i;}
      }
      ++check[index];
    }
    int total=0;
    for(int i=0;i<size;++i){
      auto e=edges[i];
      assert(e.count>=0 && e.count<=e.cap);
      total+=e.count;
      if (check[i]!=e.count) {
        // Any reordering across equal marginal scores is valid.
        for(auto f:edges) if(e.count && f.count<f.cap)
          assert(e.q+e.u/(e.n+e.count)+1e-12 >=
                 f.q+f.u/(1.0+f.n+f.count));
      }
    }
    assert(total==budget);
  }
  std::printf("20000 cases passed (%d feasible, %d fallbacks)\n",feasible,20000-feasible);
}
