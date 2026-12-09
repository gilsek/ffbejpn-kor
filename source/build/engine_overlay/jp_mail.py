GL_ONLY_ITEMS = {1209002123}


def install(server):
    import ffbe_player
    ffbe_player.ANNIVERSARY_TICKET = False
    player = server.State.player
    if player is None:
        print('JP mail: anniversary ticket off (no player yet)', flush=True)
        return
    before = list(player.mailbox)
    keep = [m for m in before
            if not any(int((it or {}).get('item_id') or 0) in GL_ONLY_ITEMS for it in (m.get('items') or []))]
    if len(keep) != len(before):
        player.data['mailbox'] = keep
        player.save(server.st.STATE_FILE, force=True)
    print('JP mail: anniversary ticket off, removed ' + str(len(before) - len(keep)) + ' Global-only mail(s)', flush=True)
