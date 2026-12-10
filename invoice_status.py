from typing import Annotated
from pydantic import Field

InvoiceStatus=Annotated[str,Field(pattern=r'^(?:unissued|partial|issued|voided|red_credited|closed_mixed|reissued_void(?::[2-9]\d*|:1\d+)?|reissued_red(?::[2-9]\d*|:1\d+)?)$')]


def status_base(value):
    return str(value or 'unissued').split(':',1)[0]
