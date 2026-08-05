def create_order(order):
    if not order.get('id'):
        raise ValueError('missing id')
    if order.get('qty', 0) <= 0:
        raise ValueError('bad qty')
    return {'status': 'created', **order}

def update_order(order):
    if not order.get('id'):
        raise ValueError('missing id')
    if order.get('qty', 0) <= 0:
        raise ValueError('bad qty')
    return {'status': 'updated', **order}
