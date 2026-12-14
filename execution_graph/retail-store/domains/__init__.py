"""Each domain owns one capability: its policies, its tools, and the service
they call. Add a domain by adding a package here and installing it in main.py.

    orders/     order status and shipment tracking
    disputes/   disputes and refunds, including the damaged-item flow

One domain may use another's service, never its tools: disputes reads
`OrdersService` to check delivery, and keeps its own tools for the rest.
"""
