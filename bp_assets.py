"""Pinned Linux amd64 companions used by Backpack 2.1.0."""
HELPERS = {
    'sing-box': (81297637,'fc9c6e6ab345f045b16a0ed10d1ff28d68e8e56e7749fca30738d1406e98d7b8'),
    'libcronet.so': (11915768,'23109c55b08829bb1a68682a61a64852b1bbf243753b153cbd8f6e4ea2c05294'),
    'naive': (12507720,'f86c52be454eebc9134aad476f3fe91fcf90df7200c3df262a4d0a3d2de85464'),
    'xray': (36577406,'8255dd939c34cf966cc91517b6324dd3c8d0bcf49ffac8beca049a38c46845ed'),
}


def companions(mode, side):
    if mode=='native':
        return ('naive',) if side else ('sing-box','libcronet.so')
    if mode in ('xhttp','vision'):
        return ('xray',)
    return ()
