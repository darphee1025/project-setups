"""Generate bank-qualified aliases for the corresponding ILB field tasks."""

from verilog_task_generator import field_tasks


def gen_task_define_block(args, regmap):
    bank = args.name.upper()
    guard = f'{bank}_ILB_TASK_DEFINE_SVH'
    print(f"`ifndef {guard}")
    print(f"`define {guard}")
    print("// Pass the bank task module instance, then call with the field task arguments.")
    for name, _, _ in field_tasks(regmap):
        print(f"`define {bank}_{name.upper()}(inst) inst.{name}_task")
    print(f"`endif // {guard}")
