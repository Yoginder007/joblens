"""A mail server for tests: speaks just enough SMTP and keeps what it receives."""
import socketserver
import threading
from email import message_from_bytes, policy
from email.message import EmailMessage


class MailServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Conversation)
        self.settings = {  # for the app that is to send its emails here
            "SMTP_HOST": "127.0.0.1", "SMTP_PORT": self.server_address[1], "SMTP_USE_TLS": False,
            "SMTP_FROM": "JobLens <alerts@joblens.example>",
        }
        self.received: list[EmailMessage] = []
        self.refuse = False

    def __enter__(self):
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def __exit__(self, *_):
        self.shutdown()
        self.server_close()


def text_of(message: EmailMessage, kind: str = "plain") -> str:
    return message.get_body((kind,)).get_content().replace("\r\n", "\n")


class _Conversation(socketserver.StreamRequestHandler):
    server: MailServer

    def handle(self):
        self._say("220 test")
        while line := self.rfile.readline():
            command = line.strip().upper()
            if command.startswith(b"DATA"):
                self._say("354 go on")
                self.server.received.append(self._message())
                self._say("250 ok")
            elif command.startswith(b"QUIT"):
                return self._say("221 bye")
            elif command.startswith(b"RCPT") and self.server.refuse:
                self._say("550 no such mailbox")
            else:
                self._say("250 ok")

    def _message(self) -> EmailMessage:
        lines = []
        while (line := self.rfile.readline()) != b".\r\n":
            lines.append(line[1:] if line.startswith(b"..") else line)
        return message_from_bytes(b"".join(lines), policy=policy.default)

    def _say(self, text: str):
        self.wfile.write(f"{text}\r\n".encode())
