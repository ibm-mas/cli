# *****************************************************************************
# Copyright (c) 2024, 2026 IBM Corporation and other Contributors.
#
# All rights reserved. This program and the accompanying materials
# are made available under the terms of the Eclipse Public License v1.0
# which accompanies this distribution, and is available at
# http://www.eclipse.org/legal/epl-v10.html
#
# *****************************************************************************

"""Maximo Real Estate and Facilities deployment sizes.

Defines the sizes that can be selected for Facilities and which of them are valid for a given
Facilities channel.  The `custom` size is only available from Facilities 9.2.0 and enables
per-agent deployment modes.
"""

from typing import List, Optional

from mas.devops.utils import isVersionEqualOrAfter

FACILITIES_CUSTOM_SIZE = "custom"

FACILITIES_SIZES = ["small", "medium", "large"]


def getAllowedFacilitiesSizes(channel: Optional[str]) -> List[str]:
    """Return the Facilities sizes that are valid for a channel.

    Channels before 9.2.0, and an empty or unset channel, allow small, medium and large.
    From 9.2.0 the `custom` size is also allowed.

    Args:
        channel (str, optional): The Facilities application channel, e.g. "9.2.x".

    Returns:
        List[str]: The allowed sizes, in display order
    """
    if channel and isVersionEqualOrAfter("9.2.0", channel):
        return FACILITIES_SIZES + [FACILITIES_CUSTOM_SIZE]
    return list(FACILITIES_SIZES)
