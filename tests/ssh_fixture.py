"""Loopback-only SSH echo service. No commands execute."""
import socket
import threading
import paramiko


class Echo(paramiko.ServerInterface):
    def __init__(self,password):
        self.password=password
        self.logins=0
        self.measurements=0
        self.received=threading.Event()
        self.key=paramiko.RSAKey.generate(2048)
        self.listener=socket.socket()
        self.listener.bind(("127.0.0.1",0))
        self.listener.listen()
        self.endpoint=(socket.AF_INET,self.listener.getsockname())
        threading.Thread(target=self.run,daemon=True).start()

    def check_auth_password(self,user,password):
        self.logins+=1
        if user=="tester" and password==self.password:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_request(self,kind,channel_id):
        return paramiko.OPEN_SUCCEEDED

    def check_channel_pty_request(self,*args):
        return True

    def check_channel_window_change_request(self,*args):
        return True

    def check_channel_shell_request(self,channel):
        return True

    def check_channel_exec_request(self,channel,command):
        from monitoring import STREAM
        if command!=STREAM.encode():
            return False
        channel.metrics=True
        return True

    def run(self):
        while True:
            try:
                client,_=self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.serve,args=(client,),daemon=True).start()

    def serve(self,client):
            transport=paramiko.Transport(client)
            transport.add_server_key(self.key)
            try:
                transport.start_server(server=self)
                channel=transport.accept(8)
                if channel:
                    channel.settimeout(8)
                    while data:=channel.recv(1024):
                        if getattr(channel,'inspect_agent',False):
                            channel.sendall(b'{"files":{},"usage":{"lightnet-link":[],"backpack":[]}}\n')
                            continue
                        if getattr(channel,'metrics',False):
                            import time
                            time.sleep(1)
                            self.measurements+=1
                            payload=b"cpu 100 0 0 100 0 0 0 0\nMemTotal: 1024 kB\nMemAvailable: 256 kB\ndisk 500 250\nuptime 90061.9\ncpu 125 0 0 175 0 0 0 0\nEND\n"
                            channel.sendall(payload if self.measurements==1 else payload.replace(b'90061',b'90121'))
                            continue
                        self.received.set()
                        channel.sendall(data)
            except (EOFError,OSError,paramiko.SSHException):
                pass
            finally:
                transport.close()
