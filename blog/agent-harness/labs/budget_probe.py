"""Ask the checked-out Eidos policy for the numbers used in chapter 04."""
import json

from eidos_runtime.context.budget import estimate_context_budget
from eidos_runtime.context.policy import context_thresholds


def measure(window: int, output: int) -> dict[str, int]:
    # Only window and output determine the reserve, not the toy payload here.
    budget = estimate_context_budget(
        {}, context_window_tokens=window, request_max_output_tokens=output,
        message_count=0, tool_call_count=0, tool_result_count=0,
    )
    return {
        "window": window, "output": output, "margin": budget.safety_margin_tokens,
        "usable": budget.usable_input_budget,
        **context_thresholds(budget.usable_input_budget).model_dump(),
    }


if __name__ == "__main__":
    sizes = [(32768, 4096), (128000, 8192), (128000, 32768), (1000000, 64000)]
    print(json.dumps([measure(*pair) for pair in sizes], indent=2))
