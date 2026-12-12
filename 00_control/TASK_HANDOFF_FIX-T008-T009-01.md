# P046 FIX-T008-T009-01 任务交接 — test_ui_modules_do_not_import_io 全量失败修复

```text
TASK_ID: P046-FIX-T008-T009-01
PROJECT_ID: P046
BASE_COMMIT: 038e2ad
GOAL: 修复 T008 与 T009 合并后暴露的全量测试失败
  （IMPLEMENTATION_PLAN §12）：tests/integration/
  test_membership_view.py::test_ui_modules_do_not_import_io 在全量
  运行时失败、单独跑通过。根因是该测试最后一行断言
  "universe_ghost.io" not in sys.modules，而 pytest 在收集阶段就
  import 全部测试模块，tests/unit/test_csv_io.py 与
  test_report_export.py 在模块级 import 了 universe_ghost.io，
  测试执行时 io 早已在 sys.modules 里——断言与执行顺序/收集顺序
  耦合，本身写错了。产品代码无问题：ui/ 确实没有 import io。
  修复只改该测试一处：保留源码级检查（正则 + csv_loader 不在
  源码中），把 sys.modules 断言改为在子进程里验证——用
  subprocess 跑一个全新的 Python 进程（PYTHONPATH=src，用主仓库
  .venv 的 python），在子进程里只 import
  universe_ghost.ui.charts 与 universe_ghost.ui.components，
  然后断言子进程的 sys.modules 里没有 universe_ghost.io。
  这样验证的是真实属性（import UI 不会把 io 拉进来），且不受
  pytest 收集顺序影响。
INPUTS:
  - 主仓库 base commit 038e2ad（T001–T009 已合入，
    全量 282 passed + 1 failed）
  - 失败测试 tests/integration/test_membership_view.py::
    test_ui_modules_do_not_import_io（第 424 行断言）
  - 实施计划 ~/workspace/verify/p046/IMPLEMENTATION_PLAN.md §12
ALLOWED_PATHS:
  - tests/integration/test_membership_view.py
    （仅 test_ui_modules_do_not_import_io 这一处）
  - 00_control/TASK_HANDOFF_FIX-T008-T009-01.md（本文件）
FORBIDDEN_PATHS:
  - src/ 下任何生产代码、其他任何测试文件、requirements.lock、
    pyproject.toml、.streamlit/config.toml、产品契约
  - 以上文件均未改动（git status 仅本任务文件，diff 只含该测试，
    已核）。
OUTPUT_PATHS:
  - tests/integration/test_membership_view.py
  - 00_control/TASK_HANDOFF_FIX-T008-T009-01.md（本文件）
COMMANDS_RUN:
  - cd ~/workspace/p046-establishment-tfix01 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q
    （修复前复现：282 passed + 1 failed）
  - cd ~/workspace/p046-establishment-tfix01 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest -q
    （修复后验收）
  - cd ~/workspace/p046-establishment-tfix01 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m pytest tests/integration/test_membership_view.py -q
  - cd ~/workspace/p046-establishment-tfix01 &&
    PYTHONPATH=src ~/workspace/p046-establishment/.venv/bin/python -m compileall src
EXIT_CODES:
  - 修复前全量 pytest: 1（282 passed, 1 failed：
    test_ui_modules_do_not_import_io 在第 424 行 AssertionError）
  - 修复后全量 pytest: 0（283 passed）
  - test_membership_view.py 单独: 0（22 passed）
  - compileall src: 0
TEST_RESULTS:
  - 修复前复现（worktree，base 038e2ad 未改）：全量 282 passed +
    1 failed，唯一失败即 test_ui_modules_do_not_import_io，
    AssertionError 在 tests/integration/test_membership_view.py:424
    （assert "universe_ghost.io" not in sys.modules），与派工简报
    描述一致。
  - 修复后全量回归 pytest：283/283 通过（178+22+83 基线），
    exit 0，12.87s。
  - 单独跑 tests/integration/test_membership_view.py：22/22 通过，
    exit 0，3.67s。
  - compileall src：exit 0。
  - 修复内容：test_ui_modules_do_not_import_io 保留源码级检查
    （正则搜 from/import universe_ghost.io + "csv_loader" 不在
    源码中，charts 与 components 各查一次）；删除本进程
    sys.modules 的两行断言，改为 subprocess.run([sys.executable,
    "-c", probe], env PYTHONPATH=<worktree>/src, timeout=120)，
    子进程只 import universe_ghost.ui.charts 与
    universe_ghost.ui.components 后断言 sys.modules 中既无
    universe_ghost.io 也无 universe_ghost.io.csv_loader，
    returncode 非 0 时把子进程 stderr 作为失败信息。新增的
    os / subprocess import 写在测试函数内部，改动严格限定在
    该测试一处，未动模块级 import。
  - 等价严格性：子进程验证与原断言检查同一属性（import UI 不拉
    io），且更严格——原断言在本进程里即使通过也只能说明“到该测
    试执行时 io 尚未被加载”，子进程验证则证明“只 import UI 时
    io 从不被加载”；源码级正则检查原样保留。未删除任何断言，
    未放宽任何检查。
EVIDENCE_PATHS:
  - 工作区 worktree：~/workspace/p046-establishment-tfix01
  - 分支：fix/t008-t009-test-ui-import；commit：8b60b6dd42b4a433f995236486e139dc98019751
    （测试修复提交；本 handoff 为后续单独提交）
  - 本 handoff：~/workspace/p046-establishment-tfix01/00_control/TASK_HANDOFF_FIX-T008-T009-01.md
    （副本：~/workspace/p046-establishment/00_control/TASK_HANDOFF_FIX-T008-T009-01.md）
CHANGED_FILES:
  - tests/integration/test_membership_view.py（仅
    test_ui_modules_do_not_import_io 一处，+27/-2 行）
SHA256:
  - tests/integration/test_membership_view.py: 1af70e21b77a4552d26de8d525d84d374c9fb532474faaa80ebbcbec1fe6824a
KNOWN_LIMITATIONS:
  1. 子进程验证每次跑该测试都额外启动一个 Python 解释器
     （import UI 模块，约 1 秒量级），全量 12.87s 内可忽略；
     若未来 UI 模块 import 变慢，该测试会相应变慢，但不影响
     正确性。
  2. 子进程用 sys.executable（即运行 pytest 的解释器，主仓库
     .venv 的 python）与 PYTHONPATH=<worktree>/src，验证的是
     worktree 内源码；若在其他 PYTHONPATH 配置下跑，子进程
     仍以 worktree 的 src 为准，不受调用方环境污染。
ROLLBACK_COMMIT: 038e2ad
STATUS: PASS
```
