"""Public catalog for one fan and one servo mechanism; legacy IDs remain stable."""

def prototype_devices(devices):
    by_id={d['id']:d for d in devices}
    # Respect an already commissioned lock role instead of targeting a simulated door.
    door=by_id.get('living-door')
    lock=by_id.get('living-lock')
    if lock and lock.get('mode') in ('hardware','edge_simulation') and not (door and door.get('mode') in ('hardware','edge_simulation')):
        door=lock
    result=[]
    for device,name in [(by_id.get('living-ac'),'Fan'),(door,'Door')]:
        if device:result.append({**device,'name':name,'room':'Prototype'})
    return result
