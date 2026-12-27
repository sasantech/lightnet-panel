"""Prepare the read-only engine mount for the panel's supplementary group."""
import os
import stat

GROUP = 10001


def prepare():
    try:
        os.mkdir('engines', 0o700)
    except FileExistsError:
        pass
    folder = os.open('engines', os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        if os.fstat(folder).st_uid != 0:
            raise SystemExit('Expected a root-owned engines directory')
        os.fchown(folder, -1, GROUP)
        os.fchmod(folder, 0o2710)
        for name in ('backpack', 'backpack-2.1.0', 'bp210-sing-box', 'bp210-libcronet.so', 'bp210-naive', 'bp210-xray', 'lightnet-link'):
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
            except FileNotFoundError:
                continue
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != 0:
                    raise SystemExit('Expected a single root-owned engine file: '+name)
                os.fchown(fd, -1, GROUP)
                os.fchmod(fd, (info.st_mode & 0o700) | 0o440)
            finally:
                os.close(fd)
    finally:
        os.close(folder)


if __name__ == '__main__':
    prepare()
