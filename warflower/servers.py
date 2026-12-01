from steam import game_servers as gs
import re
import socket
import logging


COLOR_RE = re.compile(r"\^\d")


logger = logging.getLogger("webapp")

def get_server_by_name(name):
    name = f"warflower.servers.{name}"

    components = name.split('.')
    mod = __import__(components[0])
    for comp in components[1:]:
        mod = getattr(mod, comp)

    if not issubclass(mod, GameServer):
      raise ValueError("Not today, satan")

    return mod


class GameServer:
  def __init__(self, serverid, host, port):
    self.serverid = serverid
    self.host = host
    self.port = port
    self.serveraddr = (host, port)

    self.player_count = 0
    self.server_name = serverid
    self.max_players = 0

  def servername(self):
    raise NotImplementedError("Not implemented")

  def playercount(self):
    raise NotImplementedError("Not implemented")

  def maxplayers(self):
    raise NotImplementedError("Not implemented")


class SteamServer(GameServer):
  def __init__(self, serverid, host, port):
    super().__init__(serverid, host, port)

    info = self._load_info()
    logger.info(info)
  
  def _load_info(self):
    info = {"players" : -1,
        "max_players" : -1,
        "name" : self.server_name}
    try:
      info = gs.a2s_info(self.serveraddr)
      self.info = info
    except (ConnectionRefusedError, socket.timeout) as e:
      logging.info("Data request timed out, moving on")

    return info

  def playercount(self):
    self.player_count = self._load_info()["players"]
    return self.player_count
  
  def servername(self):
    self.server_name = self._load_info()["name"]
    return self.server_name

  def maxplayers(self):
    self.max_players = self._load_info()["max_players"]
    return self.max_players

class DummyServer(GameServer):
  def __init__(self, *args, **kwargs):
    pass

  def playercount(self):
    return -1
  
  def servername(self):
    return -1

  def maxplayers(self):
    return -1

class Quake3Server(GameServer):
    """IW4x / Quake3-engine servers. Out-of-band UDP queries."""

    def __init__(self, serverid, host, port):
        super().__init__(serverid, host, port)

        info = self._load_info()
        logger.info(info)

    def _query(self, command, timeout=3):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        try:
            sock.sendto(b"\xff\xff\xff\xff" + command + b"\n", self.serveraddr)
            data, _ = sock.recvfrom(8192)
        finally:
            sock.close()
        return data[4:].decode("latin-1")

    def _load_info(self):
        info = {"players": -1,
                "max_players": -1,
                "name": self.server_name}
        try:
            lines = self._query(b"getstatus").split("\n")
            kv = lines[1].strip("\\").split("\\")
            cvars = dict(zip(kv[::2], kv[1::2]))

            players = [l for l in lines[2:] if l.strip()]

            info = {
                "players": len(players),
                "max_players": int(cvars.get("sv_maxclients", -1)),
                "name": COLOR_RE.sub("", cvars.get("sv_hostname", "")),
                "map": cvars.get("mapname", ""),
                "gametype": cvars.get("g_gametype", ""),
                "cvars": cvars,
                "playerlist": players,
            }
            self.info = info
        except (socket.timeout, OSError, IndexError, ValueError) as e:
            logger.info("Query failed (%s), moving on", e)

        return info

    def playercount(self):
        self.player_count = self._load_info()["players"]
        return self.player_count

    def servername(self):
        self.server_name = self._load_info()["name"]
        return self.server_name

    def maxplayers(self):
        self.max_players = self._load_info()["max_players"]
        return self.max_players
