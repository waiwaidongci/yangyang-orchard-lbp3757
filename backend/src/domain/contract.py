"""Input contract for 果园叶片纹理抽查."""
from pydantic import AliasChoices, BaseModel, ConfigDict, Field


SLUG = 'yangyang-orchard-lbp'
TITLE = '果园叶片纹理抽查'
METHOD = '局部二值模式编码'
TEAM = '蒲溪果园十二个分区的叶面取样班'
WORKFLOW = '巡园员按同一固定镜头取叶片灰度小片。旋转叶片会改变顺时针编码，暗部亮度漂移会扰乱绝对灰度，少量定向纹理需要回看原叶片。'
DOWNSTREAM = '交接旋转归一局部纹理码、参考批支持计数及待放大检查样片。'
RESOURCE = 'leaf-texture-windows'
WITHDRAWAL_RESOURCE = 'leaf-withdrawals'
SAMPLE_FILE = 'orchard-leaf-macro-e27.csv'
MIN_ROWS = 35


PRIMARY_OUTPUT = 'rotation_invariant_code'


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False, strict=True)
    id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    # 同一片叶拍出的几张参考小片共享叶片编号；留空时这张小片自成一叶。
    leaf: str | None = Field(
        default=None, min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$",
        validation_alias=AliasChoices("leaf", "leaf_id", "leaf_code"), populate_by_name=True,
    )
    center: int = Field(ge=0, le=255)
    nw: int = Field(ge=0, le=255)
    n: int = Field(ge=0, le=255)
    ne: int = Field(ge=0, le=255)
    e: int = Field(ge=0, le=255)
    se: int = Field(ge=0, le=255)
    s: int = Field(ge=0, le=255)
    sw: int = Field(ge=0, le=255)
    w: int = Field(ge=0, le=255)
    reference: int = Field(ge=0, le=1)


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    contrast_delta: int = Field(5, ge=1, le=30)


def leaf_of(row):
    """Rows saved before leaves were named fall back to their own patch id."""
    return row.get("leaf") or row["id"]


def normalize(rows):
    identifiers = {row["id"] for row in rows}
    if len(identifiers) != len(rows):
        raise ValueError("Observation IDs must be unique within a batch.")
    for row in rows:
        row["leaf"] = leaf_of(row)
    return rows
