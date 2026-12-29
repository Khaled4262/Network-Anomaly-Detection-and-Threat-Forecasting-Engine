from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# The same rules the dashboard's form applies (src/frontend/src/fields.js and
# record.js). Keep the two in sync if either changes.
#
# Counts stop at the largest whole number a browser can represent exactly.
Count = Annotated[int, Field(ge=0, le=2**53 - 1)]
Binary = Annotated[int, Field(ge=0, le=1)]
Rate = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Protocol = Literal["tcp", "udp", "icmp"]
Flag = Literal["SF", "S0", "S1", "S2", "S3", "REJ", "RSTO", "RSTR", "RSTOS0", "SH", "OTH"]
# Any name is allowed: a service the encoder never saw is scored as "none of the
# known ones", which is intentional.
Service = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class NetworkLogRecord(BaseModel):
    """One network connection record, matching the 41 official NSL-KDD
    features (everything data_loader.COLUMNS has except 'target' and
    'difficulty_level', which are ground-truth/metadata, not model inputs).

    protocol_type, service, and flag are sent as raw strings -- the API
    applies the same fitted OneHotEncoder used at training time before
    scoring, so callers never need to encode anything themselves.
    """

    duration: Count
    protocol_type: Protocol
    service: Service
    flag: Flag
    src_bytes: Count
    dst_bytes: Count
    land: Binary
    wrong_fragment: Count
    urgent: Count
    hot: Count
    num_failed_logins: Count
    logged_in: Binary
    num_compromised: Count
    root_shell: Binary
    # Documented as 0 or 1, but NSL-KDD itself also contains 2.
    su_attempted: Annotated[int, Field(ge=0, le=2)]
    num_root: Count
    num_file_creations: Count
    num_shells: Count
    num_access_files: Count
    num_outbound_cmds: Count
    is_host_login: Binary
    is_guest_login: Binary
    count: Count
    srv_count: Count
    serror_rate: Rate
    srv_serror_rate: Rate
    rerror_rate: Rate
    srv_rerror_rate: Rate
    same_srv_rate: Rate
    diff_srv_rate: Rate
    srv_diff_host_rate: Rate
    dst_host_count: Count
    dst_host_srv_count: Count
    dst_host_same_srv_rate: Rate
    dst_host_diff_srv_rate: Rate
    dst_host_same_src_port_rate: Rate
    dst_host_srv_diff_host_rate: Rate
    dst_host_serror_rate: Rate
    dst_host_srv_serror_rate: Rate
    dst_host_rerror_rate: Rate
    dst_host_srv_rerror_rate: Rate

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "duration": 0, "protocol_type": "tcp", "service": "http", "flag": "SF",
                "src_bytes": 215, "dst_bytes": 45076, "land": 0, "wrong_fragment": 0,
                "urgent": 0, "hot": 0, "num_failed_logins": 0, "logged_in": 1,
                "num_compromised": 0, "root_shell": 0, "su_attempted": 0, "num_root": 0,
                "num_file_creations": 0, "num_shells": 0, "num_access_files": 0,
                "num_outbound_cmds": 0, "is_host_login": 0, "is_guest_login": 0,
                "count": 1, "srv_count": 1, "serror_rate": 0.0, "srv_serror_rate": 0.0,
                "rerror_rate": 0.0, "srv_rerror_rate": 0.0, "same_srv_rate": 1.0,
                "diff_srv_rate": 0.0, "srv_diff_host_rate": 0.0, "dst_host_count": 255,
                "dst_host_srv_count": 255, "dst_host_same_srv_rate": 1.0,
                "dst_host_diff_srv_rate": 0.0, "dst_host_same_src_port_rate": 0.0,
                "dst_host_srv_diff_host_rate": 0.0, "dst_host_serror_rate": 0.0,
                "dst_host_srv_serror_rate": 0.0, "dst_host_rerror_rate": 0.0,
                "dst_host_srv_rerror_rate": 0.0,
            }
        }
    )


class PredictionResponse(BaseModel):
    """Response returned by POST /predict."""

    classification: str  # "normal" or "attack"
    label: int            # 0 = normal, 1 = attack -- same encoding train.py used
    risk_score: float     # model's predicted probability of the "attack" class
    unusual: bool         # the second detector found it unlike normal traffic


class FeatureContribution(BaseModel):
    feature: str
    contribution: float   # signed change in P(attack) credited to this feature


class ModelColumn(BaseModel):
    feature: str           # raw NSL-KDD feature name
    category: str | None   # set when the column is a one-hot of that feature


class TreePath(BaseModel):
    path: list[float]      # P(attack) at each node, root first
    # [index into columns, threshold, went left], one per split, so this is
    # always one shorter than path. Left means value <= threshold.
    splits: list[tuple[int, float, bool]]


class Driver(BaseModel):
    feature: str
    share: float           # part of the detector's score that came from this feature


class SecondCheck(BaseModel):
    score: float           # how badly the record fits the shape of normal traffic
    threshold: float       # above this it counts as unusual
    unusual: bool
    drivers: list[Driver]  # largest share first


class ExplanationResponse(BaseModel):
    """Response returned by POST /explain.

    base_rate + sum of contributions == risk_score.
    """

    base_rate: float
    risk_score: float
    contributions: list[FeatureContribution]  # largest effect first
    columns: list[ModelColumn]
    trees: list[TreePath]
    second_check: SecondCheck
