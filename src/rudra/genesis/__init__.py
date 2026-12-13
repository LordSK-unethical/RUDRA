"""RUDRA Genesis — first complete trading simulation environment.

Neutral by design: Genesis provides market information, trading mechanics
and consequences. It contains no trading intelligence, indicators, or
strategies, and selects no final reward function (see
docs/genesis/REWARD_ARCHITECTURE.md).
"""

from rudra.genesis.config import GenesisConfig
from rudra.genesis.env import GenesisEnv
from rudra.genesis.models import ActionType, GenesisAction

__all__ = ["ActionType", "GenesisAction", "GenesisConfig", "GenesisEnv"]
__version__ = "1.0.0"
