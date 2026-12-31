"""Optional per-iteration diagnostics for classic search at ee70687 and P01-P10."""

def instrument(source):
    def edit(before, after):
        nonlocal source
        if source.count(before) != 1:
            raise ValueError("Unexpected source at " + before[:60])
        source = source.replace(before, after)

    edit('#include <algorithm>', '''#include <algorithm>
#include <chrono>
#include <cstdio>''')
    edit('namespace lczero {', '''namespace {
struct CollisionProbe {
  int root = 0, budget = 0, waves = 0, reason = 0, cap = 0;
  long long raw = 0, raw_visits = 0, reverted = 0, reverted_visits = 0;
  long long charged = 0, charged_visits = 0;
};
thread_local CollisionProbe cp;
long long ProbeNow() {
  return std::chrono::duration_cast<std::chrono::nanoseconds>(
      std::chrono::steady_clock::now().time_since_epoch()).count();
}
}  // namespace

namespace lczero {''')
    edit('  GatherMinibatch();', '''  cp = {};
  const auto probe_start = ProbeNow();
  GatherMinibatch();
  const auto probe_gather = ProbeNow();
  const int probe_batch = static_cast<int>(computation_->UsedBatchSize());''')
    edit('  RunNNComputation();', '''  const int probe_total = static_cast<int>(computation_->UsedBatchSize());
  const auto probe_nn_start = ProbeNow();
  RunNNComputation();
  const auto probe_nn_end = ProbeNow();''')
    edit('  // Number of nodes processed out of order.', '''  cp.root = cur_n;
  cp.budget = collisions_left;
  cp.cap = max_out_of_order_;
  // Number of nodes processed out of order.''')
    edit('if (minibatch_size > 0 && computation_->UsedBatchSize() == 0) return;',
         '''if (minibatch_size > 0 && computation_->UsedBatchSize() == 0) {
      cp.reason = 2;
      return;
    }''')
    edit('params_.GetThreadIdlingThreshold()) {',
         'params_.GetThreadIdlingThreshold()) {\n      cp.reason = 3;')
    edit('    int new_start = static_cast<int>(minibatch_.size());',
         '    ++cp.waves;\n    int new_start = static_cast<int>(minibatch_.size());')
    edit('''      if (picked_node.IsCollision()) {
        continue;
      }
      ++non_collisions;''', '''      if (picked_node.IsCollision()) {
        ++cp.raw;
        cp.raw_visits += picked_node.multivisit;
        continue;
      }
      ++non_collisions;''')
    edit('        if (minibatch_[i].IsCollision()) {',
         '''        if (minibatch_[i].IsCollision()) {
          ++cp.reverted;
          cp.reverted_visits += minibatch_[i].multivisit;''')
    edit('if ((collisions_left -= picked_node.multivisit) <= 0) return;',
         '''++cp.charged;
        cp.charged_visits += picked_node.multivisit;
        if ((collisions_left -= picked_node.multivisit) <= 0) {
          cp.reason = 1;
          return;
        }''')
    if 'ooo_limit +=' in source:
        line = next(s for s in source.splitlines() if 'ooo_limit +=' in s)
        edit(line, line + '\n      cp.cap = ooo_limit;')
    edit("  // 7. Update the Search's status and progress information.",
         r'''  // First twelve values keep the original COLSTAT ordering.
  std::fprintf(stderr,
      "COLSTAT %d %d %d %d %lld %lld %d %d %d %lld %lld %d "
      "%lld %lld %lld %lld %d\n",
      cp.root, static_cast<int>(target_minibatch_size_), probe_batch,
      probe_total, cp.charged, cp.charged_visits, cp.budget, cp.reason,
      cp.waves, probe_gather - probe_start, probe_nn_end - probe_nn_start,
      number_out_of_order_, cp.raw, cp.raw_visits, cp.reverted,
      cp.reverted_visits, cp.cap);
''')
    return source
