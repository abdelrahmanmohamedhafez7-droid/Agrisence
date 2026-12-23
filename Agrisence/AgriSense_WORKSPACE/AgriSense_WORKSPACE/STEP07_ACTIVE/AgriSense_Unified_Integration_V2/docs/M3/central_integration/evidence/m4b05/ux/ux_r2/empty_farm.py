"""One main-owner account in a new, empty authority. Used only by `owner_preview.sh empty`."""
import os

from services.g01 import api_scope

api_scope.reset_authority()
api_scope.authority().bootstrap_owner(
    username=os.environ["CP06_OWNER"], password=os.environ["CP06_PASSWORD"],
    authority_token=os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"])
print("ok")
