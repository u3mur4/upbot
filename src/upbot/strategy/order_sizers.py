def fixed_usd(equity: float, order_size_usd: float):
    """
    Calculate the order size based on a fixed USD amount.

    Args:
        equity (int): The current equity available.
        order_size_usd (float): The fixed USD amount to use for the order size.

    Returns:
        float: The calculated order size as a fraction of the equity.
    """
    if equity < order_size_usd:
        return 0.0
    return order_size_usd / equity


def all_in_usd(equity: float):
    """
    Calculate the order size as all available equity.

    Args:
        equity (int): The current equity available.

    Returns:
        float: The order size as a fraction of the equity, which is always 1.0.
    """
    if equity <= 0:
        return 0.0
    return 1.0  # Always returns 1.0, meaning all available equity is used.
