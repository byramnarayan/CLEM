"""Critical means: a payment with a hard deadline would be short. This rule is always the floor."""


def is_critical(result: dict, inputs: dict) -> bool:
    if inputs["kind"] == "amount":
        return bool(inputs["hard_deadline"] or (inputs["blocks_hard_payment"]
                                                and result["shortfall"] > 0))
    payment = inputs["payment"]
    return bool(payment and payment["hard_deadline"] and result["shortfall"] > 0)
