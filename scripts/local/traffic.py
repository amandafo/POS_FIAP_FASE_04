"""Generate low-rate local traffic; unique flags bypass Redis to exercise all services."""
import argparse
import time
import urllib.error

from api_client import call

parser = argparse.ArgumentParser()
parser.add_argument('--seconds',type=int,default=120)
args = parser.parse_args()
deadline = time.monotonic()+args.seconds
i=0
while time.monotonic()<deadline:
    try:
        call(8002,'/flags')
        call(8004,'/evaluate?user_id=load&flag_name=missing-'+str(i))
        call(8005,'/health')
    except (urllib.error.URLError,TimeoutError):
        pass
    i+=1
    time.sleep(1)
