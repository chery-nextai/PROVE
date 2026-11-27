"""PV-SQL fixed-candidate adaptation, with byte-preserved upstream source."""
from .adapter import repair

__all__=['repair']


def make_repair(*, max_probes=5):
    """Expose only an explicit probe-stage option; default matches upstream."""
    if type(max_probes) is not int or max_probes<0:
        raise ValueError('max_probes must be a nonnegative integer')
    def configured(item,db,client,max_rounds=3):
        return repair(item,db,client,max_rounds=max_rounds,max_probes=max_probes)
    return configured
