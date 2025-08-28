import datetime
import json
import logging
import sys
import time
from datetime import timedelta
from pathlib import Path
from pprint import pformat
from typing import Union

import requests
from appdirs import user_cache_dir
from requests import Session
from requests.auth import AuthBase

logger = logging.getLogger(__name__)


class JsonWrapper:
    def __init__(self, json):
        self._raw = json

    @property
    def raw(self):
        return self._raw

    def __getattr__(self, name):
        name = self.raw.get(name)
        return self.__class__.wrap_object(name)

    def __iter__(self):
        for item in self._raw:
            yield self.__class__.wrap_object(item)

    def __str__(self):
        return str(pformat(self.raw))

    def __repr__(self):
        return repr(self.raw)

    @classmethod
    def wrap_object(cls, o):
        if isinstance(o, dict):
            return JsonWrapper(o)
        elif isinstance(o, list):
            return [cls.wrap_object(i) for i in o]
        else:
            return o


class ApiKeyAuth(AuthBase):
    key: str

    def __init__(self, key: str):
        self.key = key

    def __call__(self, r):
        r.headers['Authorization'] = self.key
        return r


class ZwiftRacing:
    session: Session
    server: str

    def __init__(self, api_key: str, server: str = "https://zwift-ranking.herokuapp.com", session: Union[Session,None]
    = None):
        if session is None:
            self.session = requests.Session()
        else:
            self.session = session
        self.session.headers.update({'User-Agent': 'ZwiftRacingClient (bakpdlbot)'})
        self.session.auth = ApiKeyAuth(api_key)
        self.server = server

    def request(self, url, *, method='GET', data=None, headers=None, **kwargs):
        if headers is None:
            headers = {}
        path = url.format(**kwargs)
        now = datetime.datetime.now(datetime.timezone.utc)

        def execute_request():
            logging.debug("%s %s%s", method, self.server, path)
            return self.session.request(method, self.server + path, data=data, headers=headers)

        response = execute_request()

        # If we hit rate limit, sleep and try again
        if response.status_code == 429:
            wait_time = timedelta(seconds=1 + int(response.headers['Retry-After']))
            logging.info("Rate limit hit, retry in %s", wait_time)
            time.sleep(wait_time.total_seconds())
            response = execute_request()

        response.raise_for_status()
        return JsonWrapper(response.json())

    def club(self, club_id: int) -> JsonWrapper:
        url = "/public/clubs/{id}"
        return self.request(url, id=club_id)

    def rider(self, rider_id: int, time: datetime.datetime = None) -> JsonWrapper:
        url = "/public/riders/{id}"
        if time is not None:
            time = str(int(time.timestamp()*1000))
            url += "/{time}"
        return self.request(url, id=rider_id, time=time)

    def riders(self, rider_ids: list[int], time: datetime.datetime = None) -> JsonWrapper:
        url = "/public/riders"
        if time is not None:
            time = str(int(time.timestamp() * 1000))
            url += "/{time}"

        headers = {
            'Content-type': 'application/json'
        }
        return self.request(url, method="POST", data=json.dumps(rider_ids), time=time, headers=headers)


if __name__ == "__main__":
    from requests_cache import CachedSession
    from pprint import pprint


    from http import client as http_client
    http_client.HTTPConnection.debuglevel = 1
    logging.basicConfig()
    logging.getLogger().setLevel(logging.DEBUG)
    requests_log = logging.getLogger("requests.packages.urllib3")
    requests_log.setLevel(logging.DEBUG)
    requests_log.propagate = True
    logging.getLogger(__name__).setLevel(logging.DEBUG)

    expire_after = timedelta(hours=12)
    cache_dir = Path(user_cache_dir('zwiftracing'))
    cache_dir.mkdir(parents=True, exist_ok=True)
    allowable_methods = ['GET', 'HEAD', 'POST']
    cached_session = CachedSession(str(cache_dir / 'zr_cache'), expire_after=expire_after, allowable_methods=allowable_methods)

    zr = ZwiftRacing(sys.argv[1], session=cached_session)
    #t = zr.club(13264)
    #pprint.pprint(t.raw)
    #pprint.pprint(",".join([str(r.riderId) for r in t.riders]))
    rider = zr.rider(514482)
    print("{r.name} - {r.race.current.rating}".format(r=rider))
    #pprint.pprint(rider.raw)
    pprint(zr.riders([26003,36224,40771,44003,51518,53539,84232,93221,116626,142802,180775]).raw)
