#!/usr/bin/env python3
__version__ = "v0.2.1-10-g6409588"  # Updated by GitHub Actions

# Brick Layers by Geek Detour
# Interlocking Layers Post-Processing Script for PrusaSlicer, OrcaSlicer, and BambuStudio
#
# Copyright (C) 2025 Everson Siqueira, Geek Detour
# 
# You can support my work on Patreon:
#  - https://www.patreon.com/c/GeekDetour
#    I really appreciate your help!
#
#
#
# IMPORTANT SETTINGS on your Slicer:
#
#  - "Inner/Outer" is the BEST setting for Walls Printing Order. 
#    "Outer/Inner" works 'most of the time', but there could be glitches.
#    "Inner/Outer/Inner" is NOT recommended.
#       But don't worry: use Inner/Outer and Brick Layers basically delivers
#       what you expected from Inner/Outer/Inner.
#
#  - PrusaSlicer: "Arachne" and "Classic" engines work equally well :)
#                  If you really need Arachne, PrusaSlicer is the way to go.
#
#  - OrcaSlicer:  "Classic" engine works very well :)
#                 "Arachne" doesn't always generate consistent loop order for inner-walls :(
#                  https://github.com/SoftFever/OrcaSlicer/issues/884
#                  I tried circumventing the problem, but it was increasing the complexity a lot!
#
#  - BambuStudio: "Classic" engine works very well :)
#                 "Arachne" has the same unpredictable loop order variations as OrcaSlicer
#                  'Cancel Object' still needs specific implementation for Bambu Printers
#
#
# About Brick Layers:
#  - https://youtu.be/9IdNA_hWiyE 
#   "Brick Layers: Stronger 3D Prints TODAY - instead of 2040"
#  - https://www.patreon.com/posts/115566868 
#   "Brick Layers": Slicers can have it Today (instead of 2040)"
#  - https://youtu.be/qqJOa46OTTs (* about this script *)
#   "Brick Layers for everybody: Prusa Slicer, Orca Slicer and Bambu Studio"
#
#    This Script transforms the arrangement of the perimeter beads on a GCode file,
#    converting the Rectangular arrangement into a Hexagonal arrangement.
#
#    The Hexagonal 3D Printing pattern is Public Domain, since 2016.
#    Batchelder: US005653925A (1995), EP0852760B1 (1996)
#
#
# Special thanks to my fellow YouTubers:
#
#  - Stefan Hermann,  "CNC Kitchen"
#  - Dr. Igor Gaspar, "My Tech Fun"
#  - Roman Tenger,    "TenTech"
#
#
#
# This program is free software: you can redistribute it and/or modify
#
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
#
# Repository:
#  - https://github.com/GeekDetour/BrickLayers


import traceback # On the very top

# LOGGING:
import logging
logger = logging.getLogger(__name__)


from typing import Dict
class ObjectEntry:
    """Stores the Name of the objects being printed, as a lightweight single object reference"""
    _registry: Dict[str, "ObjectEntry"] = {}

    def __init__(self, name: str):
        self.name = name  # Store the unique name

    def __repr__(self):
        return f"ObjectEntry({self.name})"
    
    @classmethod
    def entry_from_name(cls, name: str) -> "ObjectEntry":
        """Retrieves an ObjectEntry from the registry or creates a new one if not present."""
        if name not in cls._registry:
            cls._registry[name] = cls(name)
        return cls._registry[name]

    @classmethod
    def clear_registry(cls):
        """Clears all stored ObjectEntry instances from the registry."""
        cls._registry.clear()


import math
from typing import NamedTuple
class Point(NamedTuple):
    """Point For all calculations"""
    x: float
    y: float

    @staticmethod
    def distance_between_points(s_from, s_to):
        """Calculates Euclidean distance between two states, using .x and .y properties."""
        dx = s_to.x - s_from.x
        dy = s_to.y - s_from.y
        return math.sqrt(dx * dx + dy * dy)

    @staticmethod
    def point_along_line_forward(p_from, p_to, desired_distance):
        """Find a point `desired_distance` forward from p_from toward p_to.

        p_from and p_to must have .x and .y attributes (NamedTuple, State, etc.).
        Returns a new plain Point.
        """

        dx = p_to.x - p_from.x
        dy = p_to.y - p_from.y

        full_length = math.sqrt(dx * dx + dy * dy)

        if full_length <= 0.0:
            # No movement — just return p_from as a point
            return Point(p_from.x, p_from.y)

        # Fraction of the full line we want to move forward
        fraction = desired_distance / full_length

        # New point forward along the line
        new_x = p_from.x + dx * fraction
        new_y = p_from.y + dy * fraction

        return Point(new_x, new_y)

    @staticmethod
    def point_along_line_backward(from_pos, to_pos, distance):
        # Same as forward, but the "from" and "to" are swapped.
        direction = ((from_pos.x - to_pos.x), (from_pos.y - to_pos.y))
        length = math.sqrt(direction[0]**2 + direction[1]**2)

        if length < 1e-6:
            return to_pos  # No movement possible (tiny segment)

        scale = distance / length
        new_x = to_pos.x + direction[0] * scale
        new_y = to_pos.y + direction[1] * scale
        return Point(new_x, new_y)


class GCodeState(NamedTuple):
    """Printing State"""
    x: float
    y: float
    z: float
    e: float
    f: float
    retracted: float
    width: float
    absolute_positioning: bool
    relative_extrusion: bool
    is_moving: bool
    is_extruding: bool
    is_retracting: bool
    just_started_extruding: bool
    just_stopped_extruding: bool


class GCodeFeatureState(NamedTuple):
    """Feature State"""
    layer: int
    z: float
    height: float
    layer_change: bool
    current_object: ObjectEntry
    current_type: str
    last_type: str
    overhang_perimeter: bool
    internal_perimeter: bool
    external_perimeter: bool
    justgotinside_internal_perimeter: bool
    justleft_internal_perimeter: bool
    justgotinside_external_perimeter: bool
    just_changed_type: bool
    wiping: bool
    wipe_willfinish: bool
    wipe_justfinished: bool
    capture_height: bool


class GCodeStateBBox:
    """Bounding-Box calculator to detect non-concentric loops.
    This implementation is highly efficient, using simple vertical and horizontal calculations 
    instead of computing the Euclidean distance from centers (which would require a square root operation)."""

    __slots__ = ('min_x', 'max_x', 'min_y', 'max_y')  # Minimalist and memory-efficient!

    def __init__(self):
        self.min_x = float('inf')
        self.max_x = float('-inf')
        self.min_y = float('inf')
        self.max_y = float('-inf')

    def compute(self, state: GCodeState):
        """Feeds a point into the bounding box, updating its min/max values."""
        x = state.x
        y = state.y
        if self.min_x == float('inf'):  # First point ever
            self.min_x = x - 0.1  # Expand opposite sides to ensure nonzero size
            self.max_x = x + 0.1
            self.min_y = y - 0.1
            self.max_y = y + 0.1
        else:
            self.min_x = min(self.min_x, x)
            self.max_x = max(self.max_x, x)
            self.min_y = min(self.min_y, y)
            self.max_y = max(self.max_y, y)

    def contains(self, other) -> bool:
        """Checks if this bounding box fully contains another bounding box."""
        return (
            self.min_x <= other.min_x and  # This box starts before the other on X-axis
            self.max_x >= other.max_x and  # This box ends after the other on X-axis
            self.min_y <= other.min_y and  # This box starts before the other on Y-axis
            self.max_y >= other.max_y      # This box ends after the other on Y-axis
        )

    def get_center(self):
        """Returns the center (midpoint) of the bounding box."""
        return ((self.min_x + self.max_x) / 2, (self.min_y + self.max_y) / 2)

    def get_size(self):
        """Returns the width and height of the bounding box."""
        return (self.max_x - self.min_x, self.max_y - self.min_y)

    def copy_from(self, other: "GCodeStateBBox"):
        """Copies bounding box values from another BBox instance."""
        self.min_x = other.min_x
        self.max_x = other.max_x
        self.min_y = other.min_y
        self.max_y = other.max_y

    def reset(self):
        """Resets the bounding box to its initial infinite state."""
        self.min_x = float('inf')
        self.max_x = float('-inf')
        self.min_y = float('inf')
        self.max_y = float('-inf')

    def __repr__(self):
        """Returns a dictionary representation of the bounding box for easy debugging."""
        center_x, center_y = self.get_center()
        width, height = self.get_size()
        return f"GCodeStateBBox(center_x={center_x:.3f}, center_y={center_y:.3f}, width={width:.3f}, height={height:.3f})"


from typing import Optional
import re
class GCodeLine:
    """Encapusates one GCode line, plus print states and a reference to which Printing Object the line belongs
    It can contain a calculated `looporder` and concentric loops have the same 'contentric_grop' number
    """
    __slots__ = ('gcode', 'previous', 'current', 'object', 'looporder', 'concentric_group', 'layer')

    regex_x = re.compile(r'X[-+]?[0-9]*\.?[0-9]+')
    regex_y = re.compile(r'Y[-+]?[0-9]*\.?[0-9]+')

    def __init__(self, gcode: str, previous: Optional[GCodeState] = None,
                 current: Optional[GCodeState] = None, object_ref: Optional[ObjectEntry] = None, looporder: Optional[int] = None, concentric_group: Optional[int] = None):
        self.gcode = gcode
        self.previous = previous
        self.current = current
        self.object = object_ref  # Stores a reference (pointer) to ObjectEntry
        self.looporder = looporder
        self.concentric_group = concentric_group
        self.layer = None

    def __repr__(self):
        return (f"GCodeLine(command='{self.gcode}', "
                f"previous={self.previous}, current={self.current}, object={self.object}, looporder={self.looporder}, concentric_group={self.concentric_group})")
    
    def to_gcode(self) -> str:
        return self.gcode

    def update_xy(self, new_x, new_y):
        gcode = self.gcode
        gcode = GCodeLine.regex_x.sub(f'X{new_x}', gcode)
        gcode = GCodeLine.regex_y.sub(f'Y{new_y}', gcode)
        self.gcode = gcode

    @staticmethod
    def from_gcode(gcode: str, previous: Optional[GCodeState] = None, current: Optional[GCodeState] = None, object_ref: Optional[ObjectEntry] = None) -> "GCodeLine":
        """Creates a GCodeLine instance from a raw G-code line without modifications. That should inclute a \\n at the very end"""
        return GCodeLine(gcode, previous, current, object_ref)




class GCodeFeature:
    """
    GCodeFeature: A state tracker for parsing G-code and identifying print features.

    This class analyzes G-code lines to detect and classify different print features, such as 
    internal/external perimeters, overhangs, layer changes, and wiping commands. It maintains 
    a compact internal state using `__slots__` for efficient memory usage.

    ### Key Responsibilities:
    - Tracks **layer height (Z), layer changes, and print feature types**.
    - Identifies whether a segment is an **internal or external perimeter**, ensuring independence 
    from slicer-specific terminology (e.g., PrusaSlicer vs. OrcaSlicer).
    - Detects **overhang walls**, which are currently exclusive to OrcaSlicer.
    - Recognizes **wipe movements** (`;WIPE_START`, `;WIPE_END`) and manages their transitions.
    - Monitors **object changes** when switching between printed objects.
    - Efficiently captures **layer height information** while avoiding redundant updates.

    ### Parsing Behavior:
    - G-code comments like `;TYPE:xxx` define different print features.
    - Special markers such as `;LAYER_CHANGE` and `;Z:` update layer state.
    - Wiping operations are handled by tracking their start and end points.
    - When the print ends (`;END of PRINT`), the state resets accordingly.
    """
    __slots__ = ('layer', 'z', 'height', 'layer_change', 'current_object', 'pending_object_alias', 'current_type', 'last_type', 'overhang_perimeter', 'internal_perimeter', 'external_perimeter', 'justgotinside_internal_perimeter', 'justleft_internal_perimeter', 'justgotinside_external_perimeter', 'just_changed_type', 'wiping', 'wipe_willfinish', 'wipe_justfinished', 'capture_height')
    
    DEF_TYPES = (";TYPE:", "; FEATURE: ") # tupple, for line.startswith
    DEF_INNERPERIMETERS = {"Perimeter", "Inner wall"} # set, for fast equality check
    DEF_OUTERPERIMETERS = {"External perimeter", "Outer wall"}
    DEF_OVERHANGPERIMETERS = {"Overhang wall"}
    DEF_WIPESTARTS   = {";WIPE_START", "; WIPE_START"}
    DEF_WIPEENDS     = {";WIPE_END",   "; WIPE_END"}
    DEF_LAYERCHANGES = {";LAYER_CHANGE", "; CHANGE_LAYER"}
    DEF_LAYER_HEIGHTS = (";HEIGHT:", "; LAYER_HEIGHT: ") # tupple, for line.startswith
    DEF_LAYER_ZS      = (";Z:", "; Z_HEIGHT: ")          # tupple, for line.startswith

    DEF_START_PRINTING_OBJECTS = ("; printing object ", "; start printing object, ")
    DEF_STOP_PRINTING_OBJECTS  = ("; stop printing object ", "; stop printing object, ")

    SANE_INNERPERIMETER    = "internal_perimeter"
    SANE_OUTERPERIMETER    = "external_perimeter"
    SANE_OVERHANGPERIMETER = "overhang_perimeter"

    # Must be detected and set once:
    internal_perimeter_type = None
    external_perimeter_type = None
    const_wipe_start = None
    const_wipe_end   = None
    const_printingobject_start  = None
    const_printingobject_stop   = None
    const_layer_change   = None
    const_layer_height   = None
    const_layer_z        = None


    def __init__(self):
        self.layer = 0
        self.z = 0.0
        self.height = 0.0
        self.layer_change = False
        self.current_object: Optional[ObjectEntry] = None
        self.pending_object_alias = None
        self.current_type = ""
        self.last_type = ""
        self.overhang_perimeter = False
        self.internal_perimeter = False
        self.external_perimeter = False
        self.justgotinside_internal_perimeter = False
        self.justleft_internal_perimeter = False
        self.justgotinside_external_perimeter = False
        self.just_changed_type = False
        self.wiping = False
        self.wipe_willfinish = False
        self.wipe_justfinished = True
        self.capture_height = True


    def parse_gcode_line(self, line):
        """
        Captures a Feature definition
        Ex: Perimeter, External perimeter, Internal infill, etc...
        Anything that begins the line as: ;TYPE:xxx        
        """
        strippedline = line.strip()

        # Change Detection:
        old_internal_perimeter = self.internal_perimeter
        # Reseting
        self.just_changed_type = False
        self.justgotinside_internal_perimeter = False
        self.justgotinside_external_perimeter = False
        self.justleft_internal_perimeter = False
        self.wipe_justfinished = False
        self.layer_change = False

        if self.wipe_willfinish:
            self.wiping = False
            self.wipe_justfinished = True
            self.wipe_willfinish = False


        # This fuction (so far) only checks things that start with ";SOMETHING"
        if line and line[0] != ";":
             return self # no point in proceed checking further

        if line.startswith(self.DEF_TYPES):
            old_type = self.current_type
            self.just_changed_type = True # TODO: revise

            #new_type = line.split(";TYPE:")[1].strip()
            for prefix in self.DEF_TYPES:
                if line.startswith(prefix):
                    new_type = line[len(prefix):].strip()
                    break

            if new_type in self.DEF_INNERPERIMETERS:
                if self.internal_perimeter_type is None:
                    type(self).internal_perimeter_type = line
                self.current_type = self.SANE_INNERPERIMETER #sanitizing to be independent of PrusaSlicer, OrcaSlicer or BambuStudio
                if not self.internal_perimeter:
                    self.justgotinside_internal_perimeter = True
                self.internal_perimeter = True
                self.external_perimeter = False
                self.overhang_perimeter = False

            elif new_type in self.DEF_OUTERPERIMETERS:
                if self.external_perimeter_type is None:
                    type(self).external_perimeter_type = line
                self.current_type = self.SANE_OUTERPERIMETER #sanitizing to be independent of PrusaSlicer, OrcaSlicer or BambuStudio
                if not self.external_perimeter:
                    self.justgotinside_external_perimeter = True
                self.external_perimeter = True
                self.internal_perimeter = False
                self.overhang_perimeter = False

            elif new_type in self.DEF_OVERHANGPERIMETERS: # OrcaSlicer only, so far...
                self.current_type = self.SANE_OVERHANGPERIMETER
                self.overhang_perimeter = True

            else:
                self.internal_perimeter = False
                self.external_perimeter = False
                self.overhang_perimeter = False
                self.current_type = new_type

            if old_internal_perimeter and not self.internal_perimeter:
                self.justleft_internal_perimeter = True

        elif strippedline in self.DEF_WIPESTARTS:
            self.wiping = True
            if self.const_wipe_start is None:
                for prefix in self.DEF_WIPESTARTS:
                    if strippedline.startswith(prefix):
                        type(self).const_wipe_start = prefix + "\n"
                        break     

        elif strippedline in self.DEF_WIPEENDS:
            self.wipe_willfinish = True
            if self.const_wipe_end is None:
                for prefix in self.DEF_WIPEENDS:
                    if strippedline.startswith(prefix):
                        type(self).const_wipe_end = prefix + "\n"
                        break

        elif strippedline.startswith(self.DEF_START_PRINTING_OBJECTS):
            for prefix in self.DEF_START_PRINTING_OBJECTS:
                if strippedline.startswith(prefix):
                    object_name = strippedline[len(prefix):]
                    break
            # Captures the right 'start object' flavor used in the file being parsed
            if self.const_printingobject_start is None:
                type(self).const_printingobject_start = prefix
            if prefix == self.DEF_START_PRINTING_OBJECTS[0]:
                self.pending_object_alias = object_name
                self.current_object = ObjectEntry.entry_from_name(object_name)
            elif self.pending_object_alias is not None:
                self.pending_object_alias = None
            else:
                self.current_object = ObjectEntry.entry_from_name(object_name)

        elif strippedline.startswith(self.DEF_STOP_PRINTING_OBJECTS):
            if self.const_printingobject_stop is None:
                for prefix in self.DEF_STOP_PRINTING_OBJECTS:
                    if strippedline.startswith(prefix):
                        type(self).const_printingobject_stop = prefix
                        break
            self.pending_object_alias = None

        elif strippedline in self.DEF_LAYERCHANGES:
            if self.const_layer_change is None:
                for prefix in self.DEF_LAYERCHANGES:
                    if strippedline.startswith(prefix):
                        type(self).const_layer_change = line
                        break
            self.layer_change = True
            self.internal_perimeter = False # THIS IS TECHNICALLY WRONG! Sometimes OrcaSlicer just continues the previous Type on a new layer!
            self.external_perimeter = False # THIS IS TECHNICALLY WRONG! Sometimes OrcaSlicer just continues the previous Type on a new layer!
            self.layer += 1
            self.capture_height = True # I need to capture only once per layer.


        #elif line.startswith(";Z:"):
        elif strippedline.startswith(self.DEF_LAYER_ZS):
            for prefix in self.DEF_LAYER_ZS:
                if strippedline.startswith(prefix):
                    self.z = float(strippedline[len(prefix):])
                    break
            if self.const_layer_z is None:
                type(self).const_layer_z = prefix

        #elif line.startswith(";HEIGHT:"):
        elif strippedline.startswith(self.DEF_LAYER_HEIGHTS):
            if self.capture_height:
                for prefix in self.DEF_LAYER_HEIGHTS:
                    if strippedline.startswith(prefix):
                        self.height = float(strippedline[len(prefix):])
                        self.capture_height = False
                        break
                if self.const_layer_height is None:
                    type(self).const_layer_height = prefix

        if not self.just_changed_type:
            self.last_type = self.current_type # Allows for feature change.

        return self


    def get_state(self):
        """Returns a dictionary representation of the feature state."""
        return GCodeFeatureState(
            layer=self.layer,
            z=self.z,
            height=self.height,
            layer_change=self.layer_change,
            current_object=self.current_object,
            current_type=self.current_type,
            last_type=self.last_type,
            overhang_perimeter=self.overhang_perimeter,
            internal_perimeter=self.internal_perimeter,
            external_perimeter=self.external_perimeter,
            justgotinside_internal_perimeter=self.justgotinside_internal_perimeter,
            justleft_internal_perimeter=self.justleft_internal_perimeter,
            justgotinside_external_perimeter=self.justgotinside_external_perimeter,
            just_changed_type=self.just_changed_type,
            wiping=self.wiping,
            wipe_willfinish=self.wipe_willfinish,
            wipe_justfinished=self.wipe_justfinished,
            capture_height=self.capture_height
        )
    

class GCodeSimulator:
    """
    GCodeSimulator: A lightweight G-code state tracker.

    This class interprets individual G-code lines, updating a simulated state that reflects 
    the machine's movement, extrusion, and positioning. It calculates state changes when parsing 
    gcode lines, updating key parameters such as X, Y, Z coordinates, extrusion (E), and feed rate (F).

    ### Features:
    - Supports both **absolute (G90)** and **relative (G91)** positioning.
    - Tracks **extrusion mode** (absolute M82 / relative M83).
    - Identifies **movement commands (G0, G1, G2, G3)**, updating values accordingly.
    - Detects **maximum travel and retraction speeds** encountered in the parsed G-code.
    - Makes it easy to know track changes in extrusion sequences (just_stopped_extruding)
    - Also accounts for the WIDTH (used just on the preview of slicers: `;WIDTH:x.xx`)
    - Provides a snapshot of the current state via `get_state()`.

    It uses `__slots__` to minimize memory overhead, and make it efficient for parsing large G-code files.
    """

    __slots__ = ('x', 'y', 'z', 'e', 'f', 'retracted', 'width', 'absolute_positioning', 'relative_extrusion', 'is_moving', 'is_extruding', 'is_retracting', 'just_started_extruding', 'just_stopped_extruding', 'moved_in_xy', 'travel_speed', 'wipe_speed', 'retraction_speed', 'detraction_speed', 'retraction_length')

    DEF_WIDTHS = (";WIDTH:", "; LINE_WIDTH: ")    # tupple, for line.startswith

    # Must be detected and set once:
    const_width          = None

    def __init__(self, initial_state=None):
        self.x, self.y, self.z, self.e, self.f, self.retracted, self.width = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        self.absolute_positioning = True  # Default mode is absolute (G90)
        self.relative_extrusion = False  # Default extrusion mode is absolute (M82)
        self.is_moving = False  # Tracks whether movement is happening
        self.is_extruding = False  # Tracks whether extrusion is happening
        self.is_retracting = False  # Tracks whether extrusion is happening
        self.just_started_extruding = False
        self.just_stopped_extruding = False  # Tracks whether a MOVEMENT doesn't extrude, right after another MOVEMENT that was extruding
        self.moved_in_xy = False # Tracks movements that occur in X and Y
        self.travel_speed = 0
        self.wipe_speed = 0
        self.retraction_speed = 0
        self.detraction_speed = 0
        self.retraction_length = 0

        if initial_state:
            self.set_state(initial_state)


    def parse_gcode_line(self, rawline):
        stripline = rawline.strip()
        line = stripline

        if not line:  # Skip empty lines
            return self

        #Reset
        self.just_stopped_extruding = False

        # Remove inline comments
        line = line.partition(';')[0]

        if line:
            parts = line.split()
            command = parts[0]

            if command in ('G0', 'G1', 'G2', 'G3'):

                # Remember old extruding state for transitions
                old_extruding = self.is_extruding

                # Reset line flags
                self.moved_in_xy = False
                self.is_extruding = False
                self.is_retracting = False
                self.just_stopped_extruding = False


                # Movement commands
                abs_pos = self.absolute_positioning
                rel_ext = self.relative_extrusion


                old_x, old_y, old_z, old_e = self.x, self.y, self.z, self.e
                new_x, new_y, new_z = self.x, self.y, self.z
                new_e, new_f = self.e, self.f
                has_x, has_y, has_z, has_e, has_f = False, False, False, False, False

                for arg in parts[1:]:
                    axis = arg[0]
                    # Skip I/J if arcs
                    if axis in ('I', 'J'):
                        continue

                    val = float(arg[1:])
                    if axis == 'X':
                        new_x = val if abs_pos else (self.x + val)
                        has_x = True
                    elif axis == 'Y':
                        new_y = val if abs_pos else (self.y + val)
                        has_y = True
                    elif axis == 'Z':
                        new_z = val if abs_pos else (self.z + val)
                        has_z = True
                    elif axis == 'E':
                        # E can be absolute or relative
                        if rel_ext:
                            new_e = self.e + val
                        else:
                            new_e = val
                        has_e = True
                    elif axis == 'F':
                        new_f = val
                        has_f = True

                # Detect if there is actual X/Y/Z movement
                x_move = (new_x != old_x)
                y_move = (new_y != old_y)
                z_move = (new_z != old_z)
                had_a_movement_change = x_move or y_move or z_move # In this very line

                self.moved_in_xy = (x_move or y_move)

                just_feed_rate = ( has_f and not (has_x or has_y or has_z) )

                if (has_x or has_y or has_z):
                    # Update positions
                    self.x, self.y, self.z = new_x, new_y, new_z
                
                self.e, self.f = new_e, new_f

                extruding = False
                retracting = False
                extruded = new_e - old_e
                if extruded > 0:
                    extruding = True
                    self.is_extruding = True
                elif extruded < 0:
                    retracting = True
                    self.is_retracting = True
        
                self.retracted += extruded
                if self.retracted + 0.0001 > 0:
                    self.retracted = 0.0

                # Detect Maximum Travel Speed:
                if had_a_movement_change and new_e == old_e and self.travel_speed < new_f:
                    self.travel_speed = new_f
                    logger.debug(f"travel_speed: {new_f}, gcode: {line}")

                # Detect Retraction Length:
                if not had_a_movement_change and retracting and  abs(extruded) > self.retraction_length: # and self.retraction_speed < new_f:
                    #self.retraction_speed = new_f 
                    self.retraction_length = abs(extruded)
                    logger.debug(f"retraction_speed: {new_f}, gcode: {line}, retraction_length: {self.retraction_length}, old_e: {old_e}, new_e: {new_e}")

                if had_a_movement_change:
                    self.is_moving = True
                elif extruded != 0 and not had_a_movement_change:
                    self.is_moving = False

                if (not just_feed_rate):

                    # Transitional Marker:
                    self.just_started_extruding = (extruding and not old_extruding and had_a_movement_change)

                    # Transitional Marker:
                    if old_extruding and not self.is_extruding:
                        self.just_stopped_extruding = True

            elif command == 'G90':
                self.absolute_positioning = True

            elif command == 'G91':
                self.absolute_positioning = False

            elif command == 'M82':
                self.relative_extrusion = False

            elif command == 'M83':
                self.relative_extrusion = True

            elif command == 'G92':
                # Set axis positions (e.g. G92 X10 Y20 E0)
                for arg in parts[1:]:
                    axis = arg[0].upper()
                    if axis in "XYZE":
                        val = float(arg[1:])
                        setattr(self, axis.lower(), val)
                if self.e == 0:
                    self.retracted = 0

        elif stripline.startswith(self.DEF_WIDTHS):
            for prefix in self.DEF_WIDTHS:
                if stripline.startswith(prefix):
                    self.width = float(stripline[len(prefix):])
                    break
            if self.const_width is None:
                type(self).const_width = prefix

        return self

    def get_state(self):
        return GCodeState(
            x=self.x,
            y=self.y,
            z=self.z,
            e=self.e,
            f=self.f,
            retracted=self.retracted,
            width=self.width,
            absolute_positioning=self.absolute_positioning,
            relative_extrusion=self.relative_extrusion,
            is_moving=self.is_moving,
            is_extruding=self.is_extruding,
            is_retracting=self.is_retracting,
            just_started_extruding=self.just_started_extruding,
            just_stopped_extruding=self.just_stopped_extruding
        )

    def set_state(self, state: GCodeState):
        if not isinstance(state, GCodeState):
            raise TypeError("Expected a GCodeState instance")
        self.x = state.x
        self.y = state.y
        self.z = state.z
        self.e = state.e
        self.f = state.f
        self.retracted = state.retracted
        self.width = state.width
        self.absolute_positioning = state.absolute_positioning
        self.relative_extrusion = state.relative_extrusion
        self.is_moving = state.is_moving
        self.is_extruding = state.is_extruding
        self.is_retracting= state.is_retracting
        self.is_extruding_and_moving = state.is_extruding_and_moving
        self.just_started_extruding = state.just_started_extruding
        self.just_stopped_extruding = state.just_stopped_extruding

    def reset_state(self):
        self.x, self.y, self.z, self.e, self.f, self.retracted, self.width = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        self.absolute_positioning = True
        self.relative_extrusion = False
        self.is_moving = False
        self.is_extruding = False
        self.is_retracting = False
        self.is_extruding_and_moving = False
        self.just_started_extruding = False
        self.just_stopped_extruding = False
        self.travel_speed = 0   
        self.wipe_speed = 0
        self.retraction_speed = 0
        self.detraction_speed = 0
        self.retraction_length = 0



class LoopNode:
    """Temporary structure to track nesting relationships of LOOPS during processing."""
    __slots__ = ('depth', 'boundingbox', 'order', 'looplines', 'kids')

    concentric = 0  # Centralized variable to be incremented, so every group of tightly nested loops have the same one. No branch should have the same number.

    def __init__(self, order, boundingbox, looplines):
        self.depth = 0  # Assigned later
        self.boundingbox = boundingbox
        self.order = order  # The index of the original groups list, to be able to elaborate a 'moving' list based on that order.
        self.looplines = looplines  # the ORIGINAL list of lines (It is referenced on other structures)
        self.kids = []
    
    def propagate(self, boolean_list, depth = 0, myconcentric = None):
        if myconcentric is None:
            LoopNode.concentric += 1
            myconcentric = LoopNode.concentric

        self.depth = depth
        boolean_list[self.order] = depth % 2 == 1 or (depth == 0 and not self.kids)
        for line in self.looplines:
            line.looporder = depth
            line.concentric_group = myconcentric

        for kid in self.kids:
            if len(self.kids) > 1:
                LoopNode.concentric += 1
                myconcentric = LoopNode.concentric
            kid.propagate(boolean_list, depth + 1, myconcentric)

  
    def __repr__(self):
        return f"LoopNode(order={self.order}, depth={self.depth}, kids={self.kids}, looplines={len(self.looplines)})"



def brick_dump(text, obj, keys_to_include=None):
    if not hasattr(brick_dump, "_json"):
        import json
        brick_dump._json = json  # Cache it in a function attribute
    return(f"{text}:\n{brick_dump._json.dumps(brick_to_serializable(obj, keys_to_include), indent=4)}\n\n")

def brick_to_serializable(obj, keys_to_include=None):
    """Recursively converts objects into JSON-serializable structures, including only specified keys.
    Allows json.dumps(obj) on many of the objects of this module, for easier debugging.
    """
    if keys_to_include is None:
        keys_to_include = set()
    # Serializes GCodeLine:
    if isinstance(obj, GCodeLine):
        if len(keys_to_include) == 1:
            first_key = next(iter(keys_to_include))  # Get the single key correctly
            return getattr(obj, first_key)  # Return its value
        else:
            return {key: getattr(obj, key) for key in obj.__slots__ if key in keys_to_include}
    # Serializes LoopNode:
    elif isinstance(obj, LoopNode):
        return {
            "order": obj.order,
            "depth": obj.depth,
            "kids": [brick_to_serializable(kid, keys_to_include) for kid in obj.kids],  # Recursively serialize kids
            "looplines": len(obj.looplines)  # Serialize looplines
        }
    # Handle lists, tuples, and sets (process each item)
    elif isinstance(obj, (list, tuple, set)):
        return [brick_to_serializable(item, keys_to_include) for item in obj]
    # Handle dictionaries (convert values recursively)
    elif isinstance(obj, dict):
        return {key: brick_to_serializable(value, keys_to_include) for key, value in obj.items()}
    # Base case: return the object if it’s already serializable
    return obj



from typing import Callable, Optional
class BrickLayersProcessor:
    """
    BrickLayersProcessor: G-Code Post-Processor for Brick Layering.

    This class modifies G-code to implement the Brick Layers technique, improving part 
    strength by redistributing inner perimeters across multiple layers. It processes 
    G-code line by line, adjusting extrusion values and modifying movement paths based 
    on detected features and geometric constraints.

    ### Features:
    - **Layer-Based Processing:**
    - Starts processing at a configurable layer (`start_at_layer`).
    - Allows exclusion of specific layers (`layers_to_ignore`).
    - Detects and handles layer changes (`;LAYER_CHANGE`).

    - **Extrusion Adjustments:**
    - Applies a global extrusion multiplier (`extrusion_global_multiplier`).
    - Supports absolute and relative extrusion modes.

    - **Internal Perimeter Redistribution:**
    - Identifies **non-concentric inner perimeters** (orphaned loops).
    - Groups inner loops into concentric and non-concentric sets.
    - Moves selected loops to a higher layer for improved adhesion.

    - **Retraction and Travel Optimizations:**
    - Detects **maximum travel and retraction speeds**.
    - Inserts retractions and travel moves when necessary
    - Implements it's own 'Wiping'

    - **G-Code Feature Detection:**
    - Identifies feature types (`;TYPE:`) such as internal/external perimeters and infill.
    - Normalizes slicer-specific naming (e.g., PrusaSlicer vs. OrcaSlicer).
    - Captures object changes for Cancel Objects (`; printing object`).

    - **Progress Reporting:**
    - Supports an optional **progress callback** (`progress_callback`).
    - Provides updates on bytes processed, layers, and line counts.

    Optimized for efficiency using **line-by-line processing**, for processing Big Gcode files
    """
    def __init__(self, extrusion_global_multiplier: float = 1.05, start_at_layer: int = 3, layers_to_ignore = None, verbosity: int = 0, progress_callback: Optional[Callable[[dict], None]] = None, top_layers_to_ignore: int = 0):
        self.extrusion_global_multiplier = extrusion_global_multiplier
        self.start_at_layer = start_at_layer
        self.layers_to_ignore = layers_to_ignore
        if top_layers_to_ignore < 0:
            raise ValueError("top_layers_to_ignore cannot be negative")
        self.top_layers_to_ignore = top_layers_to_ignore
        self.last_layer_index = None
        self.last_layer_to_process = None
        self.last_layer_to_process_by_object = {}
        self.verbosity = verbosity
        self.progress_callback = progress_callback
        self.yield_objects = False
        self.justcalculate = False # If True, just perform calculations but doesn't generate the brick-layering
        self.experimental_arcflick = False # If True, turns On "ARC Flick" after wiping, an experiment to free the nozzle from stringing
        self.travel_threshold = 1.5 #mm If the distance to move between points is smaller than this, don't retract or wipe, just move.
        self.wipe_distance = 2.0  #mm Total distance we want to wipe
        self.retract_before_wipe = 0.8 # Float between 0 and 1 - if 0 all the retraction will be done in a wipe. If 1, all the retaction is without a wipe.
        self.travel_zhop = 0.4 #mm Vertical distance to move up when traveling to distante points
        self.retracted = 0.0 #mm Like a 'Debt' value: how much it has been retracted so far, for detraction to restitute later
        self.last_travelled_gcode_line = None # Experiment...
        self.last_internalperimeter_state = None # Experiment...
        self.last_internalperimeter_xy_line = None # Experiment...
        self.last_noninternalperimeter_state = None # Experiment...
        self.last_noninternalperimeter_xy_line = None # Used to re-conciliate the moved lines to their new surroundings
        self.header_info = {} # Any text to be included at the beginning of the exported file
        self.enable_header = False # If turned false, won't output the Bricklayers header information to the file
        self.z_contouring_enabled = False
        self.surface_envelopes = None
        self.infill_first_enabled = False
        self.travel_graph = {}
        self.travel_graph_components = {}
        self.travel_graph_bins = {}
        self.travel_edges = []
        self.travel_edge_bins = {}
        self.travel_route_cache = {}
        self.travel_graph_bin_size = 0.5
        self.object_travel_routers = {}
        self.print_sequence = "by layer"

    def detect_z_contouring_settings(self, line: str):
        """Detect OrcaSlicer Z-contouring (ZAA) settings from G-code comments."""
        match = re.match(r"^\s*;\s*(zaa_[a-z0-9_]+)\s*[:=]\s*(.*?)\s*$", line, re.IGNORECASE)
        if not match:
            return

        if match.group(1).lower() == "zaa_enabled":
            raw_value = match.group(2).strip().lower()
            self.z_contouring_enabled = raw_value in ("1", "true", "yes", "on")

    def detect_infill_first_setting(self, line: str):
        """Detect the slicer's infill-first setting from G-code metadata."""
        match = re.match(r"^\s*;\s*(?:is_)?infill_first\s*[:=]\s*(.*?)\s*$", line, re.IGNORECASE)
        if match:
            self.infill_first_enabled = match.group(1).strip().lower() in ("1", "true", "yes", "on")

    def detect_print_sequence_setting(self, line: str):
        match = re.match(r"^\s*;\s*print_sequence\s*[:=]\s*(.*?)\s*$", line, re.IGNORECASE)
        if match:
            sequence = match.group(1).strip().lower()
            if sequence in ("by object", "by layer"):
                self.print_sequence = sequence

    def set_progress_callback(self, callback: Callable[[dict], None]):
        """Sets the progress callback function."""
        self.progress_callback = callback

    def should_process_layer(self, layer, layers_to_ignore=(), object_name=None):
        last_layer_to_process = self.last_layer_to_process
        if object_name is not None:
            last_layer_to_process = self.last_layer_to_process_by_object.get(
                object_name, last_layer_to_process
            )
        return (
            layer >= self.start_at_layer
            and layer not in layers_to_ignore
            and (last_layer_to_process is None or layer <= last_layer_to_process)
        )

    def collect_surface_envelopes(self, gcode_stream):
        """Collect closed external-perimeter polygons, grouped by layer and object."""
        from array import array

        self.last_layer_index = None
        self.last_layer_to_process = None
        self.last_layer_to_process_by_object.clear()
        self.travel_graph.clear()
        self.travel_graph_components.clear()
        self.travel_graph_bins.clear()
        self.travel_edges.clear()
        self.travel_edge_bins.clear()
        self.travel_route_cache.clear()
        self.object_travel_routers.clear()
        self.infill_first_enabled = False
        feature = GCodeFeature()
        simulator = GCodeSimulator()
        envelopes = {}
        travel_records = []
        pending_travel_records = []
        after_object_stop = False
        stopped_object_name = None
        first_print_layer = None
        first_print_layer_by_object = {}
        last_print_layer_by_object = {}
        last_print_layer = None
        last_extrusion_line = None
        object_graphs = {}
        ring = None
        ring_layer = None
        ring_object = None

        def finish_ring():
            nonlocal ring, ring_layer, ring_object
            if ring is not None and len(ring) >= 8:
                start_x, start_y = ring[0], ring[1]
                end_x, end_y = ring[-2], ring[-1]
                if math.hypot(end_x - start_x, end_y - start_y) <= 0.25:
                    ring[-2:] = array("d", (start_x, start_y))
                    layer_envelopes = envelopes.setdefault(ring_layer, {})
                    layer_envelopes.setdefault(ring_object, []).append(ring)
            ring = None
            ring_layer = None
            ring_object = None

        for line_number, line in enumerate(gcode_stream, start=1):
            self.detect_infill_first_setting(line)
            self.detect_print_sequence_setting(line)
            previous_state = simulator.get_state()
            simulator.parse_gcode_line(line)
            feature.parse_gcode_line(line)
            object_name = feature.current_object.name if feature.current_object is not None else None
            stripped_line = line.strip()
            starts_object = stripped_line.startswith("; printing object ") or stripped_line.startswith("; start printing object, ")
            if starts_object:
                if after_object_stop:
                    if object_name == stopped_object_name:
                        travel_records.extend(pending_travel_records)
                    pending_travel_records.clear()
                    after_object_stop = False
                stopped_object_name = object_name
            command = line.partition(";")[0].strip().split(maxsplit=1)
            is_motion = bool(command and command[0] in ("G0", "G1", "G2", "G3"))

            if is_motion and simulator.is_extruding and simulator.is_moving:
                if first_print_layer is None:
                    first_print_layer = feature.layer
                last_print_layer = feature.layer
                if object_name is not None:
                    first_print_layer_by_object.setdefault(object_name, feature.layer)
                    last_print_layer_by_object[object_name] = feature.layer
                last_extrusion_line = line_number

            if (
                is_motion
                and simulator.moved_in_xy
                and not simulator.is_extruding
                and (not simulator.is_retracting or feature.wiping)
            ):
                start = (round(previous_state.x, 2), round(previous_state.y, 2))
                end = (round(simulator.x, 2), round(simulator.y, 2))
                if start != end and "; BRICK:" not in line:
                    record = (line_number, feature.layer, object_name, start, end)
                    if after_object_stop:
                        pending_travel_records.append(record)
                    else:
                        travel_records.append(record)

            if stripped_line.startswith("; stop printing object "):
                stopped_object_name = object_name
                after_object_stop = True

            if ring is not None and (
                not feature.external_perimeter
                or feature.layer != ring_layer
                or object_name != ring_object
            ):
                finish_ring()

            if (
                feature.external_perimeter
                and is_motion
                and simulator.is_extruding
                and simulator.is_moving
            ):
                if ring is None:
                    ring = array("d", (previous_state.x, previous_state.y))
                    ring_layer = feature.layer
                    ring_object = object_name
                ring.extend((simulator.x, simulator.y))

        finish_ring()
        self.last_layer_index = feature.layer if last_print_layer is None else last_print_layer
        if self.top_layers_to_ignore:
            self.last_layer_to_process = self.last_layer_index - self.top_layers_to_ignore
            self.last_layer_to_process_by_object = {
                object_name: layer - self.top_layers_to_ignore
                for object_name, layer in last_print_layer_by_object.items()
            }
        if first_print_layer is not None and last_extrusion_line is not None:
            startup_layer_count = 3
            for line_number, layer, object_name, start, end in travel_records:
                object_first_layer = first_print_layer_by_object.get(object_name, first_print_layer)
                if layer < object_first_layer + startup_layer_count or line_number > last_extrusion_line:
                    continue
                distance = math.hypot(end[0] - start[0], end[1] - start[1])
                if object_name is None:
                    self.travel_graph.setdefault(start, {})[end] = distance
                    self.travel_graph.setdefault(end, {})[start] = distance
                else:
                    graph = object_graphs.setdefault(object_name, {})
                    graph.setdefault(start, {})[end] = distance
                    graph.setdefault(end, {})[start] = distance

        self._index_travel_graph()
        for object_name, graph in object_graphs.items():
            router = BrickLayersProcessor()
            router.travel_graph = graph
            router.travel_graph_bin_size = self.travel_graph_bin_size
            router._index_travel_graph()
            self.object_travel_routers[object_name] = router
        for layer_envelopes in envelopes.values():
            for object_name, polygons in layer_envelopes.items():
                layer_envelopes[object_name] = BrickLayersProcessor.prepare_surface_envelope(polygons)
        return envelopes

    def _index_travel_graph(self):
        self.travel_edges.clear()
        self.travel_edge_bins.clear()
        snap_tolerance = 0.08
        snap_tolerance_squared = snap_tolerance * snap_tolerance
        nearby_points = {}
        for point in self.travel_graph:
            cell_x = math.floor(point[0] / snap_tolerance)
            cell_y = math.floor(point[1] / snap_tolerance)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for other in nearby_points.get((cell_x + dx, cell_y + dy), ()):
                        distance_squared = (point[0] - other[0]) ** 2 + (point[1] - other[1]) ** 2
                        if 1e-8 < distance_squared <= snap_tolerance_squared:
                            distance = math.sqrt(distance_squared)
                            self.travel_graph[point][other] = distance
                            self.travel_graph[other][point] = distance
            nearby_points.setdefault((cell_x, cell_y), []).append(point)

        components = {}
        component_id = 0
        for point in self.travel_graph:
            if point in components:
                continue
            components[point] = component_id
            pending = [point]
            while pending:
                current = pending.pop()
                for neighbor in self.travel_graph[current]:
                    if neighbor not in components:
                        components[neighbor] = component_id
                        pending.append(neighbor)
            component_id += 1
        self.travel_graph_components = components

        bins = {}
        for point in self.travel_graph:
            cell = (
                math.floor(point[0] / self.travel_graph_bin_size),
                math.floor(point[1] / self.travel_graph_bin_size),
            )
            bins.setdefault(cell, []).append(point)
        self.travel_graph_bins = bins

        edge_bins = {}
        for point, neighbors in self.travel_graph.items():
            for neighbor in neighbors:
                if point >= neighbor:
                    continue
                edge_id = len(self.travel_edges)
                self.travel_edges.append((point, neighbor))
                x1, y1 = point
                x2, y2 = neighbor
                length = math.hypot(x2 - x1, y2 - y1)
                sample_count = max(1, math.ceil(length / self.travel_graph_bin_size))
                seen_cells = set()
                for sample in range(sample_count + 1):
                    fraction = sample / sample_count
                    cell = (
                        math.floor((x1 + (x2 - x1) * fraction) / self.travel_graph_bin_size),
                        math.floor((y1 + (y2 - y1) * fraction) / self.travel_graph_bin_size),
                    )
                    if cell not in seen_cells:
                        edge_bins.setdefault(cell, []).append(edge_id)
                        seen_cells.add(cell)
        self.travel_edge_bins = edge_bins
        self.travel_route_cache.clear()

    def _nearest_travel_node(self, x: float, y: float):
        bin_x = math.floor(x / self.travel_graph_bin_size)
        bin_y = math.floor(y / self.travel_graph_bin_size)
        nearest = None
        nearest_distance_squared = 0.15 * 0.15
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for point in self.travel_graph_bins.get((bin_x + dx, bin_y + dy), ()):
                    distance_squared = (point[0] - x) ** 2 + (point[1] - y) ** 2
                    if distance_squared < nearest_distance_squared:
                        nearest = point
                        nearest_distance_squared = distance_squared
        return nearest

    def _nearest_travel_edge(self, x: float, y: float):
        bin_x = math.floor(x / self.travel_graph_bin_size)
        bin_y = math.floor(y / self.travel_graph_bin_size)
        candidate_edges = set()
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                candidate_edges.update(self.travel_edge_bins.get((bin_x + dx, bin_y + dy), ()))

        nearest = None
        nearest_distance_squared = 1.5 * 1.5
        for edge_id in candidate_edges:
            start, end = self.travel_edges[edge_id]
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            length_squared = dx * dx + dy * dy
            fraction = 0.0 if length_squared == 0 else max(
                0.0,
                min(1.0, ((x - start[0]) * dx + (y - start[1]) * dy) / length_squared),
            )
            projection = (start[0] + fraction * dx, start[1] + fraction * dy)
            distance_squared = (projection[0] - x) ** 2 + (projection[1] - y) ** 2
            if distance_squared < nearest_distance_squared:
                nearest = (start, end, projection, fraction, distance_squared)
                nearest_distance_squared = distance_squared
        return nearest

    def _find_graph_path(self, start_access, target_access):
        """Find the lowest-cost path between endpoint access candidates in one A* search."""
        import heapq

        target_nodes = {node for node, _, _ in target_access}
        if not start_access or not target_nodes:
            return None

        frontier = []
        came_from = {}
        cost_so_far = {}
        start_connectors = {}
        target_connectors = {}

        for node, connector, access_cost in start_access:
            if access_cost >= cost_so_far.get(node, float("inf")):
                continue
            cost_so_far[node] = access_cost
            came_from[node] = None
            start_connectors[node] = connector
            heuristic = min(math.hypot(target[0] - node[0], target[1] - node[1]) for target in target_nodes)
            heapq.heappush(frontier, (access_cost + heuristic, access_cost, node))

        for node, connector, access_cost in target_access:
            if access_cost < target_connectors.get(node, (None, float("inf")))[1]:
                target_connectors[node] = (connector, access_cost)

        best_cost = float("inf")
        best_route = None

        while frontier:
            estimated_cost, current_cost, current = heapq.heappop(frontier)
            if current_cost != cost_so_far[current]:
                continue
            if estimated_cost >= best_cost:
                break

            if current in target_connectors:
                target_connector, target_cost = target_connectors[current]
                total_cost = current_cost + target_cost
                if total_cost < best_cost:
                    graph_path = []
                    path_node = current
                    while path_node is not None:
                        graph_path.append(path_node)
                        path_node = came_from[path_node]
                    graph_path.reverse()

                    start_node = graph_path[0]
                    route = list(start_connectors[start_node])
                    route.extend(graph_path[1:])
                    route.extend(reversed(target_connector[:-1]))
                    best_route = route
                    best_cost = total_cost

            for neighbor, edge_cost in self.travel_graph[current].items():
                new_cost = current_cost + edge_cost
                if new_cost < cost_so_far.get(neighbor, float("inf")):
                    cost_so_far[neighbor] = new_cost
                    came_from[neighbor] = current
                    heuristic = min(
                        math.hypot(target[0] - neighbor[0], target[1] - neighbor[1])
                        for target in target_nodes
                    )
                    heapq.heappush(frontier, (new_cost + heuristic, new_cost, neighbor))

        return best_route

    def _travel_access_candidates(self, x: float, y: float):
        nearest_node = self._nearest_travel_node(x, y)
        if nearest_node is not None:
            return [(nearest_node, [(x, y), nearest_node], math.hypot(nearest_node[0] - x, nearest_node[1] - y))]

        nearest_edge = self._nearest_travel_edge(x, y)
        if nearest_edge is None:
            return []

        start, end, projection, fraction, distance_squared = nearest_edge
        connector_distance = math.sqrt(distance_squared)
        edge_length = math.hypot(end[0] - start[0], end[1] - start[1])
        return [
            (
                start,
                [(x, y), projection, start],
                connector_distance + fraction * edge_length,
            ),
            (
                end,
                [(x, y), projection, end],
                connector_distance + (1.0 - fraction) * edge_length,
            ),
        ]

    def find_travel_route(self, start_state, target_state, object_name=None):
        """Find a short route through Orca's layer-agnostic XY travel network."""
        if object_name is not None:
            router = self.object_travel_routers.get(object_name)
            return router.find_travel_route(start_state, target_state) if router is not None else None
        if not self.travel_graph:
            return None

        start_xy = (round(start_state.x, 2), round(start_state.y, 2))
        target_xy = (round(target_state.x, 2), round(target_state.y, 2))
        cache_key = (start_xy, target_xy)
        if cache_key in self.travel_route_cache:
            return self.travel_route_cache[cache_key]
        reverse_key = (target_xy, start_xy)
        if reverse_key in self.travel_route_cache:
            reverse_route = self.travel_route_cache[reverse_key]
            route = list(reversed(reverse_route)) if reverse_route is not None else None
            self.travel_route_cache[cache_key] = route
            return route

        start_access = self._travel_access_candidates(*start_xy)
        target_access = self._travel_access_candidates(*target_xy)
        start_components = {self.travel_graph_components[node] for node, _, _ in start_access}
        target_components = {self.travel_graph_components[node] for node, _, _ in target_access}
        if not start_components.intersection(target_components):
            self.travel_route_cache[cache_key] = None
            self.travel_route_cache[reverse_key] = None
            return None

        best_route = self._find_graph_path(start_access, target_access)

        if best_route is None:
            self.travel_route_cache[cache_key] = None
            self.travel_route_cache[reverse_key] = None
            return None

        simplified = [best_route[0]]
        for index in range(1, len(best_route) - 1):
            point = best_route[index]
            previous = simplified[-1]
            following = best_route[index + 1]
            first_vector = (point[0] - previous[0], point[1] - previous[1])
            second_vector = (following[0] - point[0], following[1] - point[1])
            cross = first_vector[0] * second_vector[1] - first_vector[1] * second_vector[0]
            dot = first_vector[0] * second_vector[0] + first_vector[1] * second_vector[1]
            if abs(cross) > 0.0001 or dot < 0:
                simplified.append(point)
        if len(best_route) > 1:
            simplified.append(best_route[-1])

        if len(self.travel_route_cache) >= 20000:
            self.travel_route_cache.clear()
        self.travel_route_cache[cache_key] = simplified
        self.travel_route_cache[reverse_key] = list(reversed(simplified))
        return simplified

    def _cached_travel_moves(self, start_state, target_state, simulator, object_name=None):
        """Emit an XY reposition through Orca waypoints when a route is available."""
        from_gcode = GCodeLine.from_gcode
        route = self.find_travel_route(start_state, target_state, object_name)
        if route:
            moves = self._travel_waypoint_moves(route[1:], simulator)
        else:
            moves = [
                from_gcode(
                    f"G1 X{target_state.x} Y{target_state.y} F{int(simulator.travel_speed)} ; BRICK: Calculated to next coordinate\n"
                )
            ]

        if moves:
            self.last_travelled_gcode_line = moves[-1]
            self.last_internalperimeter_xy_line = moves[-1]
        return moves

    @staticmethod
    def _travel_waypoint_moves(waypoints, simulator):
        from_gcode = GCodeLine.from_gcode
        travel_speed = int(simulator.travel_speed)
        return [
            from_gcode(
                f"G1 X{x:.2f} Y{y:.2f} F{travel_speed} ; BRICK: Orca Travel Waypoint\n"
            )
            for x, y in waypoints
        ]

    @staticmethod
    def prepare_surface_envelope(polygons):
        """Index outline edges by Y band for fast containment and clearance checks."""
        band_height = 2.0
        edges = []
        y_bands = {}
        min_x = min_y = float("inf")
        max_x = max_y = float("-inf")

        for polygon in polygons:
            point_count = len(polygon) // 2
            for index in range(point_count - 1):
                x1, y1 = polygon[index * 2], polygon[index * 2 + 1]
                x2, y2 = polygon[(index + 1) * 2], polygon[(index + 1) * 2 + 1]
                edge_id = len(edges)
                dx = x2 - x1
                dy = y2 - y1
                edges.append((
                    x1, y1, x2, y2,
                    min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2),
                    dx, dy, dx * dx + dy * dy,
                ))
                min_x = min(min_x, x1, x2)
                max_x = max(max_x, x1, x2)
                min_y = min(min_y, y1, y2)
                max_y = max(max_y, y1, y2)

                first_band = math.floor(min(y1, y2) / band_height)
                last_band = math.floor(max(y1, y2) / band_height)
                for band in range(first_band, last_band + 1):
                    y_bands.setdefault(band, []).append(edge_id)

        return {
            "edges": edges,
            "y_bands": y_bands,
            "band_height": band_height,
            "bounds": (min_x, min_y, max_x, max_y),
        }

    @staticmethod
    def point_inside_surface_envelope(x: float, y: float, envelope, clearance: float) -> bool:
        """Check material-side containment and bead clearance using nearby outline edges."""
        edges = envelope["edges"]
        if not edges:
            return False

        min_x, min_y, max_x, max_y = envelope["bounds"]
        if x < min_x or x > max_x or y < min_y or y > max_y:
            return False

        band_height = envelope["band_height"]
        y_bands = envelope["y_bands"]
        inside = False
        point_band = math.floor(y / band_height)
        clearance_squared = clearance * clearance
        first_band = math.floor((y - clearance) / band_height)
        last_band = math.floor((y + clearance) / band_height)
        for band in range(first_band, last_band + 1):
            for edge_id in y_bands.get(band, ()):
                (
                    x1, y1, x2, y2, edge_min_x, edge_min_y, edge_max_x, edge_max_y,
                    dx, dy, segment_length_squared,
                ) = edges[edge_id]
                if band == point_band and (y1 > y) != (y2 > y):
                    crossing_x = x1 + (y - y1) * dx / dy
                    if x < crossing_x:
                        inside = not inside

                if (
                    edge_max_x < x - clearance
                    or edge_min_x > x + clearance
                    or edge_max_y < y - clearance
                    or edge_min_y > y + clearance
                ):
                    continue

                if segment_length_squared:
                    projection = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / segment_length_squared))
                    nearest_x = x1 + projection * dx
                    nearest_y = y1 + projection * dy
                else:
                    nearest_x, nearest_y = x1, y1

                if (x - nearest_x) ** 2 + (y - nearest_y) ** 2 < clearance_squared:
                    return False

        return inside

    def loop_fits_next_layer(self, loop) -> bool:
        """Only raise a loop when it fits inside the next layer's outline."""
        if self.surface_envelopes is None or not loop or loop[0].layer is None:
            return True

        layer_envelopes = self.surface_envelopes.get(loop[0].layer + 1)
        if not layer_envelopes:
            return False

        object_name = loop[0].object.name if loop[0].object is not None else None
        polygons = layer_envelopes.get(object_name)
        if not polygons:
            return False

        for line in loop:
            if (
                line.previous is None
                or line.current is None
                or not line.current.is_extruding
                or not line.current.is_moving
            ):
                continue

            start = line.previous
            end = line.current
            length = math.hypot(end.x - start.x, end.y - start.y)
            width = end.width if end.width > 0 else start.width
            clearance = max(width / 2.0, 0.2)
            sample_spacing = max(min(width / 2.0, 0.25), 0.1)
            sample_count = max(1, math.ceil(length / sample_spacing))

            for sample in range(sample_count + 1):
                fraction = sample / sample_count
                x = start.x + (end.x - start.x) * fraction
                y = start.y + (end.y - start.y) * fraction
                if not self.point_inside_surface_envelope(x, y, polygons, clearance):
                    return False

        return True

    @staticmethod
    def loop_has_z_contouring(loop, nominal_z: Optional[float] = None) -> bool:
        """Return whether a loop has non-planar extrusion or a Z offset from its layer."""
        for line in loop:
            if (
                line.previous is not None
                and line.current is not None
                and line.current.is_extruding
                and line.current.is_moving
                and (
                    abs(line.current.z - line.previous.z) > 0.001
                    or (
                        nominal_z is not None
                        and abs(line.current.z - nominal_z) > 0.001
                    )
                )
            ):
                return True
        return False

    # Processing Progress:
    # Which is delegated to an external function
    # You can write your own progress function without changing this class!
    def update_progress(self, bytesprocessed: int, text: str, linecount: int, layercount: int):
        if self.progress_callback:
            self.progress_callback({
                "bytesprocessed": bytesprocessed,
                "text": text,
                "linecount": linecount,
                "layercount": layercount,
                "verbosity": self.verbosity
            })


    @staticmethod
    def new_line_from_multiplier(myline, extrusion_multiplier):
        # Calculates the Relative Extrusion based on the absolute extrusion values of the simulator
        e_val = myline.current.e - myline.previous.e

        # Apply multipliers:
        e_val = e_val * extrusion_multiplier

        parts = myline.gcode.split()  # Split the line into components
        for i, part in enumerate(parts):
            if part.startswith("E"):  # Found the extrusion value
                parts[i] = f"E{e_val:.5f}"  # Replace only the E value
                break  # No need to keep looking
        command = " ".join(parts)  # Reconstruct the G-code line

        myline.gcode = command + "\n"
        return myline # keeps the states, just change the actual gcode string

    def set_header_info(self, dict):
        self.header_info = dict

    def gen_header_lines(self, gcodeline_wrap = True) -> list:
        """
        Args:
            gcodeline_wrap (bool): 
                - True returns a list of GCodeLine objects.
                - False returns a list of plain string lines.
        """
        t = []
        pf  = ";=="
        bar = "=============================="

        t.append(bar)
        t.append(" BrickLayers Post-Processed")
        # Loop through key/values to build header
        for key, value in self.header_info.items():
            t.append(f" {key}: {value}")     
        t.append(bar)
        t.append("")

        # Prefix each line with pf and add line breaks
        output = []
        for line in t:
            txt = f"{pf}{line}\n" if line else f"\n"
            if gcodeline_wrap:
                output.append(GCodeLine.from_gcode(txt))
            else:
                output.append(txt)
        return output

    def travel_to(self, target_state, simulator, feature, loop = None, start_state = None, z = None, object_name=None):
        from_gcode = GCodeLine.from_gcode # faster lookup
        gcodes = []

        travel_threshold = self.travel_threshold
        travel_speed = int(simulator.travel_speed)
        current_object = getattr(feature, "current_object", None)
        if object_name is None and current_object is not None:
            object_name = current_object.name
        source_object = loop[-1].object.name if loop and loop[-1].object is not None else None
        if source_object is not None and object_name is not None and source_object != object_name:
            if self.print_sequence == "by layer":
                return self._travel_between_objects(
                    target_state, simulator, feature, loop, z
                )
            return []

        if loop is not None:
            start_pos = loop[-1].current
        elif start_state is not None:
            start_pos = start_state
        else:
            start_pos = target_state

        move_z = ""
        zhop = self.travel_zhop
        hopping_z = ""
        if z is not None:
            move_z = f" Z{z:.2f}"
            hopping_z = f" Z{(z + zhop):.2f}"
        if Point.distance_between_points(start_pos, target_state) < travel_threshold :
            travel_route = self.find_travel_route(start_pos, target_state, object_name)
            # Simple Travel - no wipe nor retraction (very close travel)
            if travel_route:
                for index, (x, y) in enumerate(travel_route[1:], start=1):
                    final_move_z = move_z if index == len(travel_route) - 1 else ""
                    move = from_gcode(f"G1 X{x:.2f} Y{y:.2f}{final_move_z} F{travel_speed} ; BRICK: Travel (no-retraction)\n")
                    gcodes.append(move)
                    self.last_travelled_gcode_line = move
                    self.last_internalperimeter_xy_line = move
                if len(travel_route) == 1 and z is not None:
                    gcodes.append(from_gcode(f"G1 Z{z:.2f} F{travel_speed} ; BRICK: Travel (no-retraction)\n"))
            else:
                move = from_gcode(f"G1 X{target_state.x} Y{target_state.y}{move_z} F{travel_speed} ; BRICK: Travel (no-retraction)\n") # Simple Move
                gcodes.append(move)
                self.last_travelled_gcode_line = move # last move tracking
                self.last_internalperimeter_xy_line = move
            gcodes.append(from_gcode(f"G1 F{int(target_state.f)} ; BRICK: Feed Rate (no wipe)\n")) # Simple Feed
            return gcodes

        # Retraction, Wipe, Travel, Unretraction
        route_start = start_pos
        wipe_points = []
        if simulator.retraction_length > 0 and simulator.retraction_speed > 0:
            # Retraction:
            if simulator.wipe_speed == 0:
                retraction = simulator.retraction_length
            else:
                retraction = simulator.retraction_length * self.retract_before_wipe
            gcodes.append(from_gcode(f"G1 E-{retraction:.2f} F{int(simulator.retraction_speed)} ; BRICK: Retraction \n"))
            self.retracted = self.retracted + retraction # Retraction Debt

            # Wipe:
            if loop is not None and simulator.wipe_speed > 0 and self.retract_before_wipe < 1:
                wipe_lines = self.wipe(loop, simulator, feature)
                gcodes.extend(wipe_lines)
                for wipe_line in wipe_lines:
                    x = GCodeLine.regex_x.findall(wipe_line.gcode)
                    y = GCodeLine.regex_y.findall(wipe_line.gcode)
                    if x and y:
                        start_pos = Point(float(x[-1][1:]), float(y[-1][1:]))
                        if "; BRICK: Wipe" in wipe_line.gcode:
                            wipe_points.append((start_pos.x, start_pos.y))

        travel_route = self.find_travel_route(route_start, target_state, object_name)
        retrace_wipe = bool(travel_route and wipe_points)
        if travel_route is None and Point.distance_between_points(route_start, start_pos) > 1e-6:
            travel_route = self.find_travel_route(start_pos, target_state, object_name)

        # Travel:
        if travel_route:
            if z is not None:
                gcodes.append(from_gcode(f"G1 Z{z + zhop:.2f} F{travel_speed} ; BRICK: Travel Z-Hop\n"))
            if retrace_wipe:
                # Return to the cached route's original endpoint after wiping shifted away from it.
                return_points = [*reversed(wipe_points[:-1]), (route_start.x, route_start.y)]
                for x, y in return_points:
                    move = from_gcode(f"G1 X{x:.2f} Y{y:.2f} F{travel_speed} ; BRICK: Return from wipe\n")
                    gcodes.append(move)
                    self.last_travelled_gcode_line = move
                    self.last_internalperimeter_xy_line = move
            for x, y in travel_route[1:]:
                move = from_gcode(f"G1 X{x:.2f} Y{y:.2f} F{travel_speed} ; BRICK: Orca Travel Waypoint\n")
                gcodes.append(move)
                self.last_travelled_gcode_line = move
                self.last_internalperimeter_xy_line = move
            if z is not None:
                gcodes.append(from_gcode(f"G1 Z{z:.2f} F{travel_speed} ; BRICK: Target Position\n"))
        else:
            move = from_gcode(f"G1 X{target_state.x} Y{target_state.y}{hopping_z} F{travel_speed} ; BRICK: Target Position\n")
            gcodes.append(move)
            self.last_travelled_gcode_line = move # last move tracking
            self.last_internalperimeter_xy_line = move
            if z is not None:
                gcodes.append(from_gcode(f"G1 Z{z:.2f} ; BRICK: Target Position\n"))
        
        # Unretraction:
        if self.retracted > 0 and simulator.retraction_speed > 0:
            gcodes.append(from_gcode(f"G1 E{self.retracted:.2f} F{int(simulator.retraction_speed)} ; BRICK: Unretract\n"))
            self.retracted = 0 # Cancel the Debt

        return gcodes


    def _travel_between_objects(self, target_state, simulator, feature, loop, z):
        from_gcode = GCodeLine.from_gcode
        gcodes = self.wipe(loop, simulator, feature, wipe_distance=3.0, retract_amount=0.0)
        source_z = loop[-1].current.z
        target_z = target_state.z if z is None else z
        hopping_z = source_z + self.travel_zhop
        travel_speed = int(simulator.travel_speed)

        gcodes.append(from_gcode(f"G1 Z{hopping_z:.2f} F{travel_speed} ; BRICK: Object transition Z-Hop\n"))
        retraction = max(
            0.0,
            simulator.retraction_length - abs(simulator.retracted) - self.retracted,
        )
        if retraction > 0 and simulator.retraction_speed > 0:
            gcodes.append(from_gcode(
                f"G1 E-{retraction:.2f} F{int(simulator.retraction_speed)} ; BRICK: Object transition retraction\n"
            ))
            self.retracted += retraction

        move = from_gcode(
            f"G1 X{target_state.x:.2f} Y{target_state.y:.2f} F{travel_speed} ; BRICK: Object transition travel\n"
        )
        gcodes.append(move)
        self.last_travelled_gcode_line = move
        self.last_internalperimeter_xy_line = move
        if target_z != hopping_z:
            gcodes.append(from_gcode(f"G1 Z{target_z:.2f} F{travel_speed} ; BRICK: Object transition Z-Down\n"))
        if self.retracted > 0 and simulator.retraction_speed > 0:
            gcodes.append(from_gcode(
                f"G1 E{self.retracted:.2f} F{int(simulator.retraction_speed)} ; BRICK: Object transition unretract\n"
            ))
            self.retracted = 0
        return gcodes


    def wipe(self, loop, simulator, feature, wipe_distance=None, retract_amount=None):
        """
        Process a loop to generate a wiping path (repeating part of the already-printed loop while retracting).

        Populates:
            moving_points: list of points to move to.
            moving_distances: list of distances between those points.
            moving_extrusions: list of extrusion values (retractions) to match.
        """
        from_gcode = GCodeLine.from_gcode

        wipe_distance = self.wipe_distance if wipe_distance is None else wipe_distance

        # Total retraction for Wiping:
        total_extrusion_to_retract = (
            simulator.retraction_length * (1 - self.retract_before_wipe)
            if retract_amount is None else retract_amount
        )
        #print(f"---self.retract_before_wipe:{self.retract_before_wipe} total_extrusion_to_retract:{total_extrusion_to_retract} wipe_distance:{wipe_distance}\n")

        # Calculate how much extrusion to retract per mm traveled
        extrusion_per_mm = total_extrusion_to_retract / wipe_distance

        # Current position is the end of the last segment (current nozzle position)
        start_pos = loop[-1].current

        gcodes = []

        if Point.distance_between_points(start_pos, loop[0].previous) < 1:
            # Forward wipe: follow the loop in its normal order
            wipe_mode = 'forward'
            path = loop
        else:
            # Backward wipe: reverse the loop and walk backwards
            wipe_mode = 'backward'
            path = reversed(loop)

        # Output lists
        traveled = 0.0
        moving_points = []
        moving_distances = []
        moving_extrusions = []

        for line in path:
            if line.current.is_extruding:
                if wipe_mode == 'forward':
                    from_pos = line.previous
                    to_pos = line.current
                else:  # backward mode
                    from_pos = line.current
                    to_pos = line.previous

                segment_length = Point.distance_between_points(from_pos, to_pos)

                if segment_length <= 1e-6:
                    continue

                if traveled + segment_length >= wipe_distance:
                    needed_distance = wipe_distance - traveled
                    target_point = Point.point_along_line_forward(from_pos, to_pos, needed_distance)

                    moving_points.append(target_point)
                    moving_distances.append(needed_distance)
                    moving_extrusions.append(needed_distance * extrusion_per_mm)
                    break
                else:
                    moving_points.append(to_pos)
                    moving_distances.append(segment_length)
                    moving_extrusions.append(segment_length * extrusion_per_mm)

                    traveled += segment_length
                    cur_pos = to_pos

        # Debug output (optional, but useful during development)
        # logger.debug(f"Wipe: {len(moving_points)} points, {traveled:.3f}mm covered, {sum(moving_extrusions):.3f}mm retracted, distances: {moving_distances}, extrusions: {moving_extrusions}")

        # print(moving_points)
        # print(moving_extrusions)

        gcodes.append(from_gcode(feature.const_wipe_start)) # ";WIPE_START\n"
        gcodes.append(from_gcode(f"G1 F{int(simulator.wipe_speed)}\n"))
        move = None
        for point, extrusion in zip(moving_points, moving_extrusions):
            extrusion_command = f" E-{extrusion:.5f}" if extrusion else ""
            move = from_gcode(f"G1 X{point.x:.3f} Y{point.y:.3f}{extrusion_command} ; BRICK: Wipe \n")
            gcodes.append(move)
        if move is not None:
            self.last_travelled_gcode_line = move # last move tracking
            self.last_internalperimeter_xy_line = move
        gcodes.append(from_gcode(feature.const_wipe_end)) # ";WIPE_END\n"

        self.retracted = self.retracted + total_extrusion_to_retract # Retraction Debt

        # TODO: Incorporate the experimental_arcflick 

        return gcodes


    # TODO: salvage `experimental_arcflick` into the new wipe feature and remove this:
    def wipe_movement(self, loop, target_state, simulator, feature, z = None):
        from_gcode = GCodeLine.from_gcode

        travel_threshold = self.travel_threshold
        wipe_distance = self.wipe_distance

        stopped_pull = simulator.retraction_length * 0.8  # 80% first, stopped
        moving_pull  = simulator.retraction_length * 0.2  # 20% while travelling

        total_extrusion_to_retract = moving_pull  # Total retraction for Wiping

        # Calculate how much extrusion to retract per mm traveled
        extrusion_per_mm = total_extrusion_to_retract / wipe_distance

        # Current position is the end of the last segment (current nozzle position)
        start_pos = loop[-1].current

        gcodes = [] 

        if Point.distance_between_points(start_pos, target_state) < travel_threshold :
            gcodes.append(from_gcode(f"G1 X{target_state.x} Y{target_state.y} F{int(simulator.travel_speed)} ; BRICK: Travel (no-wipe)\n")) # Simple Move
            gcodes.append(from_gcode(f"G1 F{int(target_state.f)} ; BRICK: Feed Rate (no wipe)\n")) # Simple Feed
            return gcodes # Don't perform a wipe

        if Point.distance_between_points(start_pos, loop[0].previous) < 1:
            # Forward wipe: follow the loop in its normal order
            wipe_mode = 'forward'
            path = loop
        else:
            # Backward wipe: reverse the loop and walk backwards
            wipe_mode = 'backward'
            path = reversed(loop)

        # Output lists
        traveled = 0.0
        moving_points = []
        moving_distances = []
        moving_extrusions = []

        for line in path:
            if line.current.is_extruding:
                if wipe_mode == 'forward':
                    from_pos = line.previous
                    to_pos = line.current
                else:  # backward mode
                    from_pos = line.current
                    to_pos = line.previous

                segment_length = Point.distance_between_points(from_pos, to_pos)

                if segment_length <= 1e-6:
                    continue

                if traveled + segment_length >= wipe_distance:
                    needed_distance = wipe_distance - traveled
                    target_point = Point.point_along_line_forward(from_pos, to_pos, needed_distance)

                    moving_points.append(target_point)
                    moving_distances.append(needed_distance)
                    moving_extrusions.append(needed_distance * extrusion_per_mm)
                    break
                else:
                    moving_points.append(to_pos)
                    moving_distances.append(segment_length)
                    moving_extrusions.append(segment_length * extrusion_per_mm)

                    traveled += segment_length
                    cur_pos = to_pos


            # Debug output (optional, but useful during development)
            logger.debug(f"Wipe: {len(moving_points)} points, {traveled:.3f}mm covered, {sum(moving_extrusions):.3f}mm retracted, distances: {moving_distances}, extrusions: {moving_extrusions}")

        print(moving_points)
        print(moving_extrusions)

        zhop = self.travel_zhop
        hopping_z = ""
        if z is not None:
            hopping_z = f" Z{(z + zhop):.2f}"

        if self.experimental_arcflick:
            # wipe with cleaning flick and travel:
            gcodes.append(from_gcode(f"G1 E-{stopped_pull:.2f} F{int(simulator.retraction_speed)} ; BRICK: Retraction \n"))
            gcodes.append(from_gcode(feature.const_wipe_start)) # ";WIPE_START\n"
            gcodes.append(from_gcode(f"G1 F{int(simulator.wipe_speed)}\n"))
            for point, extrusion in zip(moving_points, moving_extrusions):
                gcodes.append(from_gcode(f"G1 X{point.x:.3f} Y{point.y:.3f} E-{extrusion:.5f} ; BRICK: Wipe \n"))
            gcodes.append(from_gcode(feature.const_wipe_end)) # ";WIPE_END\n"
            gcodes.append(from_gcode(f"G1 F{int(simulator.travel_speed)} ; BRICK: Flick Speed\n"))

            if len(moving_points) > 1:
                P = moving_points[-2]
                C = moving_points[-1]
            elif len(moving_points) == 1:
                P = start_pos
                C = moving_points[-1]
            T = target_state


            I, J, arc_command = self.cleaning_flick_arc(C.x, C.y, T.x, T.y, 1.0)
            flick = f"{arc_command} Z{(z+zhop):.2f} I{I:.3f} J{J:.3f} ; Cleaning-Flick ARC\n" # ARC going UP

            # I, J, arc_command = self.cleaning_flick_arc(C.x, C.y, T.x, T.y, 0.9) # Smaller Radius
            # flick = f"{arc_command} Z{(z+zhop):.3f} I{I:.3f} J{J:.3f} F{int(simulator.travel_speed)} ; Cleaning-Flick ARC\n" # ARC on same X-Y Plane

            gcodes.append(from_gcode(flick))
            #logger.debug(f"\n\nCleaning flick: Px:{P.x} Py:{P.y} Cx:{C.x} Cy:{C.y} Cz:{z+zhop} Tx:{T.x} Ty:{T.y} Tz:{z} \n{flick}\n")

            gcodes.append(from_gcode(f"G1 X{target_state.x} Y{target_state.y}{hopping_z} F{int(simulator.travel_speed)} ; BRICK: Target Position\n"))
            gcodes.append(from_gcode(f"G1 Z{z:.2f} ; BRICK: Target Position\n"))
            if z is not None:
                gcodes.append(from_gcode(f"G1 Z{z:.2f} ; BRICK: Target Position\n"))
            gcodes.append(from_gcode(f"G1 E{simulator.retraction_length:.2f} F{int(simulator.retraction_speed)} ; BRICK: Urnetract\n"))

        elif simulator.retraction_speed>0 and simulator.wipe_speed>0:
            # wipe with travel:
            gcodes.append(from_gcode(f"G1 E-{stopped_pull:.2f} F{int(simulator.retraction_speed)} ; BRICK: Retraction \n"))
            gcodes.append(from_gcode(feature.const_wipe_start))
            gcodes.append(from_gcode(f"G1 F{int(simulator.wipe_speed)}\n"))
            for point, extrusion in zip(moving_points, moving_extrusions):
                gcodes.append(from_gcode(f"G1 X{point.x:.3f} Y{point.y:.3f} E-{extrusion:.5f} ; BRICK: Wipe \n"))
            gcodes.append(from_gcode(feature.const_wipe_end))
            gcodes.append(from_gcode(f"G1 X{target_state.x} Y{target_state.y}{hopping_z} F{int(simulator.travel_speed)} ; BRICK: Target Position\n"))
            if z is not None:
                gcodes.append(from_gcode(f"G1 Z{z:.2f} ; BRICK: Target Position\n"))
            gcodes.append(from_gcode(f"G1 E{simulator.retraction_length:.2f} F{int(simulator.retraction_speed)} ; BRICK: Urnetract\n"))
        else:
            # travel without wiping
            gcodes.append(from_gcode(f"G1 X{target_state.x} Y{target_state.y}{hopping_z} F{int(simulator.travel_speed)} ; BRICK: Target Position\n"))
            if z is not None:
                gcodes.append(from_gcode(f"G1 Z{z:.2f} ; BRICK: Target Position\n"))
        return gcodes


    @staticmethod
    def cleaning_flick_arc(Cx, Cy, Tx, Ty, radius):
        """
        Calculates:
            - I, J offsets for the arc's center (relative to C)
            - Whether to use G2 (CW) or G3 (CCW) to exit toward T
        
        C = current position (where arc starts)
        T = target position (where the arc should aim at when leaving)
        radius = desired arc radius
        """
        # Vector from C to T
        dx = Tx - Cx
        dy = Ty - Cy
        angle_to_T = math.atan2(dy, dx)

        # Compute both possible centers (90 degrees left and right of C->T vector)
        center_cw_x = Cx + radius * math.cos(angle_to_T - math.pi / 2)
        center_cw_y = Cy + radius * math.sin(angle_to_T - math.pi / 2)

        center_ccw_x = Cx + radius * math.cos(angle_to_T + math.pi / 2)
        center_ccw_y = Cy + radius * math.sin(angle_to_T + math.pi / 2)

        # For each center, calculate the vector from center to C
        vcw_x = Cx - center_cw_x
        vcw_y = Cy - center_cw_y

        vccw_x = Cx - center_ccw_x
        vccw_y = Cy - center_ccw_y

        # Check the cross product to determine which one flows correctly toward T
        cross_cw = vcw_x * dy - vcw_y * dx
        cross_ccw = vccw_x * dy - vccw_y * dx

        if cross_cw > cross_ccw:
            # CW (G2) is the better fit
            I = center_cw_x - Cx
            J = center_cw_y - Cy
            arc_command = "G2"
        else:
            # CCW (G3) is the better fit
            I = center_ccw_x - Cx
            J = center_ccw_y - Cy
            arc_command = "G3"

        return I, J, arc_command
        #return f"{arc_command} Z{Cz:.3f} I{I:.3f} J{J:.3f} ; Cleaning-Flick ARC\n"


    @staticmethod
    def calculate_loop_depth(group_perimeter):
        """Classify loops by nesting depth, alternating raised and nominal walls."""
        moving_order = [False] * len(group_perimeter)
        nodes = []
        bounds = []
        areas = []
        objects = []
        for loop_index, loop in enumerate(group_perimeter):
            bb = GCodeStateBBox()
            for line in loop:
                if line.current.is_extruding:
                    bb.compute(line.current)
            nodes.append(LoopNode(loop_index, bb, loop))
            bounds.append((bb.min_x, bb.min_y, bb.max_x, bb.max_y))
            areas.append((bb.max_x - bb.min_x) * (bb.max_y - bb.min_y))
            objects.append(loop[0].object if loop else None)

        roots = []
        for child_index, child in enumerate(nodes):
            child_bounds = bounds[child_index]
            parent_index = min(
                (
                    index
                    for index, parent in enumerate(nodes)
                    if index != child_index
                    and objects[index] is objects[child_index]
                    and parent.boundingbox.contains(child.boundingbox)
                    and (bounds[index] != child_bounds or index > child_index)
                ),
                key=lambda index: (areas[index], index),
                default=None,
            )
            if parent_index is None:
                roots.append(child)
            else:
                nodes[parent_index].kids.append(child)

        LoopNode.concentric = 0
        for root in roots:
            root.propagate(moving_order)
        return moving_order


    def generate_deffered_perimeters(self, myline, deffered, extrusion_multiplier, extrusion_multiplier_preview, feature, simulator, buffer):
        """Creates the new intermediate "Brick Layer" for the deffered perimeters on a higher Z, recalculating extrusions"""
        from_gcode = GCodeLine.from_gcode #cache the lookup

        if len(deffered) > 0:
            target_z = feature.z + feature.height/2
            target_z_formated = f"{target_z:.2f}"
            higher_z = feature.z + feature.height + 0.2 # Z-Hop
            higher_z_formated = f"{higher_z:.2f}"

            # if logger.isEnabledFor(logging.DEBUG):
            #     logger.debug(brick_dump("deffered_perimeters", deffered, {"gcode"}))
            #     #logger.debug(brick_dump("deffered_perimeters", deffered, {"gcode", "object"}))

            current_object = None
            previous_loop = None
            previous_perimeter = 0
            concentric_group = 0
            previous_concentric_group = 0
            should_create_moveup = False

            deffered[:] = [[loop for loop in perimeter if loop] for perimeter in deffered]
            deffered[:] = [perimeter for perimeter in deffered if perimeter]
            if not deffered:
                return

            # Iterate through the deffered_perimeters and add lines to the buffer_lines;
            for perimeter_index, deffered_perimeter in enumerate(deffered):
                is_first_perimeter = (perimeter_index == 0)
                is_last_perimeter = (perimeter_index == len(deffered) - 1)
                new_perimeter = True

                for loop_index, deffered_loop in enumerate(deffered_perimeter):
                    is_first_loop = (loop_index == 0)
                    is_last_loop = (loop_index == len(deffered_perimeter) - 1)
                    new_loop = True

                    for line_index, deffered_line in enumerate(deffered_loop):
                        is_first_line = (line_index == 0)
                        is_last_line = (line_index == len(deffered_loop) - 1)
                        concentric_group = deffered_line.concentric_group
                        new_object = False

                        ##########
                        # In the beginning of the layer
                        if is_first_perimeter and is_first_loop and is_first_line:
                            xy_line_to_adjust = self.last_noninternalperimeter_xy_line
                            if xy_line_to_adjust is not None and not xy_line_to_adjust.current.is_extruding:
                                route = self.find_travel_route(
                                    xy_line_to_adjust.previous,
                                    deffered_line.previous,
                                    deffered_line.object.name if deffered_line.object is not None else None,
                                ) if xy_line_to_adjust.previous is not None else None
                                if route and len(route) > 1:
                                    first_x, first_y = route[1]
                                    xy_line_to_adjust.gcode = (
                                        f"G1 X{first_x:.2f} Y{first_y:.2f} Z{higher_z_formated} "
                                        f"F{int(simulator.travel_speed)} ; BRICK: Travel Fix Up\n"
                                    )
                                    buffer.extend(self._travel_waypoint_moves(route[2:], simulator))
                                else:
                                    xy_line_to_adjust.gcode = f"G1 X{deffered_line.previous.x} Y{deffered_line.previous.y} Z{higher_z_formated} F{int(simulator.travel_speed)} ; BRICK: Travel Fix Up\n"
                                self.last_noninternalperimeter_xy_line = None
                            else:
                                should_create_moveup = True
                            if feature.current_object is not None:
                                buffer.append(from_gcode(f"{feature.const_printingobject_stop}{feature.current_object.name}\n"))
                            if not deffered_line.current.relative_extrusion:
                                # If the gcode was using absolute extrusion, insert an M83 for Relative Extrusion
                                buffer.append(from_gcode("M83 ; BRICK: Change to Relative Extrusion\n"))
                            buffer.append(from_gcode(feature.const_layer_change)) # ex: ;LAYER_CHANGE
                            buffer.append(from_gcode(f"{feature.const_layer_z}{target_z_formated}\n")) # ex: ;Z:2.4
                            buffer.append(from_gcode(f";{target_z_formated}\n")) # TODO: Will it Break Bambu Studio Preview? They don't use it...
                            buffer.append(from_gcode(f"{feature.const_layer_height}{feature.height:.2f}\n")) # ex: ;HEIGHT:0.2
                            if should_create_moveup:
                                #buffer.append(from_gcode(f"G1 Z{higher_z_formated} F{int(simulator.travel_speed)} ; BRICK: Z-Hop UP\n"))
                                buffer.extend(
                                    self.travel_to(
                                        deffered_line.previous,
                                        simulator,
                                        feature,
                                        None,
                                        myline.previous,
                                        higher_z,
                                        object_name=deffered_line.object.name if deffered_line.object is not None else None,
                                    )
                                )
                            buffer.append(from_gcode(f"G1 Z{target_z_formated} F{int(simulator.travel_speed)} ; BRICK: Z-Hop Down\n"))

                            buffer.append(from_gcode(feature.internal_perimeter_type))
                            buffer.append(from_gcode(f"{simulator.const_width}{deffered_line.current.width:.2f}\n")) # avoid thin lines from the previous layer
                        ##########

                        #logger.info(f"loop_order: {loop_order} previous_loop_order: {previous_loop_order} object: {current_object}\n")


                        if current_object is not deffered_line.object:
                            # Stops printing the previous object, begins the new one:
                            if current_object is not None:
                                buffer.append(from_gcode(f"{feature.const_printingobject_stop}{current_object.name}\n"))
                            if previous_loop is not None:
                                buffer.extend(self.travel_to(deffered_line.previous, simulator, feature, previous_loop, None, target_z, deffered_line.object.name if deffered_line.object is not None else None))
                            else:
                                buffer.extend(self.travel_to(deffered_line.previous, simulator, feature, None, deffered_line.previous, target_z, deffered_line.object.name if deffered_line.object is not None else None))
                            buffer.append(from_gcode(f"{feature.const_printingobject_start}{deffered_line.object.name}\n"))
                            buffer.append(from_gcode(f"G1 F{int(deffered_line.previous.f)} ; BRICK: FeedRate\n"))
                            new_object = True
                            current_object = deffered_line.object
                        elif new_loop and is_first_line:
                            if previous_loop is not None:
                                buffer.extend(self.travel_to(deffered_line.previous, simulator, feature, previous_loop, None, target_z, deffered_line.object.name if deffered_line.object is not None else None))
                            else:
                                buffer.extend(self.travel_to(deffered_line.previous, simulator, feature, None, deffered_line.previous, target_z, deffered_line.object.name if deffered_line.object is not None else None))
                            buffer.append(from_gcode(f"G1 F{int(deffered_line.previous.f)} ; BRICK: FeedRate\n"))



                        # Actually adding the internal perimeter line, with a recalculated extrusion:
                        calculated_line = BrickLayersProcessor.new_line_from_multiplier(deffered_line, extrusion_multiplier)
                        buffer.append(calculated_line) # Actual Insertion of the Loop Line



                        ##########
                        # The last thing of the layer:
                        if (is_last_perimeter and is_last_loop and is_last_line and current_object is not None):
                            #"Cancel Object" Feature, stopping the very last object.
                            buffer.append(from_gcode(f"; stop printing object {current_object.name}\n"))
                        if (is_last_perimeter and is_last_loop and is_last_line and not deffered_line.current.relative_extrusion):
                            # If the gcode was using absolute extrusion, insert an M82 to return to Absolute Extrusion
                            buffer.append(from_gcode("M82 ; BRICK: Return to Absolute Extrusion\n"))
                            # Resets the correct absolute extrusion register for the next feature:
                            buffer.append(from_gcode(f"G92 E{myline.previous.e} ; BRICK: Resets the Extruder absolute position\n"))
                        ##########

                        if previous_perimeter != perimeter_index:
                            previous_perimeter = perimeter_index
                        # Reset:
                        new_loop = False
                        new_object = False
                        new_perimeter = False

                    previous_concentric_group = concentric_group  # allows to identify when should RETRACT to another non-concentric region of the perimeter 
                    previous_loop = deffered_loop
        
            deffered.clear() # Clearing the structure
            
            # Insert a safe point to continue this line:
            # TODO: Should retract before? Create a custom retraction if the next line starts further away from the end of the last deffered perimeter
            if deffered_line.object is myline.object:
                buffer.extend(
                    self._cached_travel_moves(
                        deffered_line.current,
                        myline.previous,
                        simulator,
                        myline.object.name if myline.object is not None else None,
                    )
                )
            elif self.print_sequence == "by layer":
                buffer.extend(
                    self.travel_to(
                        myline.previous,
                        simulator,
                        feature,
                        previous_loop,
                        None,
                        myline.previous.z,
                        myline.object.name if myline.object is not None else None,
                    )
                )
            buffer.append(from_gcode(f"G1 F{int(deffered_line.previous.f)} ; BRICK: Feed Rate\n")) # Simple Feed

            # TODO: Eliminate double-travels, passing the "buffer_lines" through optimization... EDIT: maybe it is not really necessary...



    def process_gcode(self, gcode_stream):
        """
        THIS IS THE MAIN FUNCTION OF THE SCRIPT
        """
        from_gcode = GCodeLine.from_gcode #cache the lookup

        if self.infill_first_enabled:
            if self.yield_objects:
                yield from (from_gcode(line) for line in gcode_stream)
            else:
                yield from gcode_stream
            return

        if self.top_layers_to_ignore and self.last_layer_index is None:
            raise RuntimeError("collect_surface_envelopes must run before processing top-layer exclusions")

        extrusion_global_multiplier = self.extrusion_global_multiplier
        start_at_layer = self.start_at_layer
        layers_to_ignore = self.layers_to_ignore
        verbosity = self.verbosity

        # Layers to not apply BrickLayers:
        if layers_to_ignore is None:
            layers_to_ignore = []

        # Feature Detector:
        # identifies the feature changes, named objects, layer height, etc.
        feature = GCodeFeature()

        # GCode Simulator:
        # simulates the movements at every parsed line, calculating position of X, Y, Z and E (yes, it supports absolute extrusion)
        # it also knows the current width applied, when it is extruding, or just stopped extruding
        simulator = GCodeSimulator()
        current_state = simulator.get_state() # capturing the current state (where the current line would take the printer) 
        previous_state = current_state        # and also the previous state (where it was by the previous line)
        
        # Progress Indication Varibles:
        bytes_received = 0

        special_accel_command = None
        current_object = None

        # Extrusion Multipliers:
        extrusion_multiplier = extrusion_global_multiplier # keeping a separate name in case I want to change the extrusion_multiplier at some layers
        first_layer_multiplier = extrusion_global_multiplier * 1.5

        # Applying just a "fourth" of the increment on `;WIDTH:` for a more realistic preview
        # otherwhise it looks incredibly exagerated (it doesn't affect the printing)
        extrusion_multiplier_preview = (((extrusion_multiplier - 1) / 4) +1)

        # Buffers:
        buffer_lines = []  # Temporary storage for parsed line objects
        group_perimeter = [] # In case an External Perimeter is created before in Internal Perimeter (just for debugging snippets out of real context) #TODO: better description...
        deffered_perimeters = [] # [ [ [loop1, loop2, loop3...] ], [ [loop1, loop2, loop3...] ]... ]   Perimeters -> Loops -> Lines
        kept_loops          = [] # [loop1, loop2, loop3...]  Loops -> Lines
        temp_list = [] # used in the process to separate the loops that will move from the loops will stay in the current layer.

        # Detections (will be turned false once are done)
        still_in_header = True
        detect_speeds = True

        # uggly flags:
        knife_activated = False
        layer_changed_during_internal_perimeter = False

        # includes the BrickLayer Header Information to the GCode
        if self.enable_header:
            buffer_lines.extend(self.gen_header_lines())

        # Process the G-code
        #READING ONE LINE AT A TIME FROM A GENERATOR (the input)
        for line_number, line in enumerate(gcode_stream, start=1):
            bytes_received += len(line.encode("utf-8")) 


            #
            #   Settings header:
            #
            self.detect_z_contouring_settings(line)
            self.detect_print_sequence_setting(line)

            if still_in_header:
                if line.startswith(";TYPE:Custom"):
                    still_in_header = False
                if line.startswith("; perimeters extrusion width = "): # TODO: could be interesting to change WIDTH for internal perimeters (using the multiplier)
                    pass

            #update the state of the current simulator:
            simulator.parse_gcode_line(line)
            current_state = simulator.get_state()

            #identify feature changes in current gcode line, also using the simulator on the previous line state:
            feature.parse_gcode_line(line)
            if feature.current_object is not current_object:
                self.last_internalperimeter_state = None
                self.last_internalperimeter_xy_line = None
                self.last_noninternalperimeter_state = current_state
                self.last_noninternalperimeter_xy_line = None
                self.last_travelled_gcode_line = None
                current_object = feature.current_object

            if feature.current_object is not None:
                #logger.info(f"Printing Object (cancel object): \"'{feature.current_object.name}'\"\n")
                pass

            myline = from_gcode(line) # Data Structure containing the GCODE ("content") of the current line
            myline.object = feature.current_object
            myline.layer = feature.layer

            if feature.layer == start_at_layer:
                extrusion_multiplier = first_layer_multiplier
            else:
                extrusion_multiplier = extrusion_global_multiplier


            #logger.info(f"IP: {feature.internal_perimeter}, JL: {feature.justleft_internal_perimeter} - Line: {line_number}, gcode:{line}")



            # Detecting Speeds from the file:
            if detect_speeds == True: # it must begin as True - there is no default speeds (override down). It changes to False once speeds are detected
                if simulator.retraction_speed == 0 and feature.wiping :
                    simulator.retraction_speed = simulator.f
                if simulator.wipe_speed == 0 and feature.wipe_willfinish:
                    simulator.wipe_speed = simulator.f
                if simulator.detraction_speed == 0 and simulator.retraction_speed > 0 and simulator.is_extruding:
                    simulator.detraction_speed = simulator.f
                if simulator.wipe_speed > 0 and simulator.detraction_speed > 0 and simulator.retraction_speed > 0:
                    detect_speeds = False
                    # Overriding: (if you neeed)
                    #simulator.retraction_length = 1.0 #mm
                    #simulator.detraction_speed = 1800.0 #mm/sec
                    logger.debug(f"\n\n travel_speed: {simulator.travel_speed}\n wipe_speed: {simulator.wipe_speed}\n retraction_speed: {simulator.retraction_speed}\n detraction_speed: {simulator.detraction_speed}\n retraction_length: {simulator.retraction_length}\n\n")


            if layer_changed_during_internal_perimeter and simulator.is_extruding and simulator.is_moving:
                # Hacking the weird situation where an internal perimeter began before a layer change 
                # and just continues after that, without any indication of ;TYPE:inner_wall
                # Not ideal for the Loop Order, but keeps things working
                # Might be related to this OrcaSlicer bug: 
                # https://github.com/SoftFever/OrcaSlicer/issues/884
                feature.internal_perimeter = True
                layer_changed_during_internal_perimeter = False #Resets


            # Logging each line in case of extreme debugging:
            #logger.info(f"Line: {line_number}, gcode:{line}")


            #
            #   Captures all the GCode lines for an "Internal Perimeter"
            #   storing every line on a data structure tha allows reordering
            #
            if feature.internal_perimeter:
                # Internal Perimeter is about to start!
                # Needs to group the lines in Loops
                    

                if self.should_process_layer(
                    feature.layer,
                    layers_to_ignore,
                    feature.current_object.name if feature.current_object is not None else None,
                ): # Allows the processor to ignore certain layers
                    # If it got inside, this Inner Perimeter should be Brick-Layer Processed!
                    myline.previous = previous_state    # attach the previous simulated state to the line
                    myline.current = current_state      # attach the current  simulated state to the line
                    myline.object = feature.current_object # Reference to the Currently Printing Object, for the "Cancel Object" feature

                    #logger.info(f"retracted:{simulator.retracted} is_extruding:{simulator.is_extruding} is_moving:{simulator.is_moving} just_stopped_extruding:{simulator.just_stopped_extruding} is_retracting:{simulator.is_retracting} - {myline.gcode.strip()}")

                    ### Centauri Carbon, FLSUN, BambuLab... have special commands that must be preserved before ;TYPE: External perimeter
                    if myline.gcode.startswith(("SET_VELOCITY_LIMIT ", "M204 ")):
                        special_accel_command = myline # saves for later
                        continue  # skips this line


                    if not knife_activated and (feature.wiping or simulator.retracted < 0 or simulator.just_stopped_extruding):
                        knife_activated = True
                    elif knife_activated and simulator.is_extruding and simulator.is_moving:
                        knife_activated = False
                    elif knife_activated and not feature.wiping and myline.gcode.startswith("G1 F"):
                        knife_activated = False

                    if  feature.justgotinside_internal_perimeter: # This should only execute once, when it reached ";Inner Wall" or ";Perimeter"
                        # Append the start of a perimeter to the buffer:
                        #buffer_lines.append(myline) # EDGE CASE: not appending, in case there is nothing to be kept...

                        # Starting a new perimeter group:
                        group_loop = [] # Whis will be a group of lines that makes a closed Loop.
                        group_perimeter = []
                        group_perimeter.append(group_loop) # the group_loop starts empty
                        deffered_perimeters.append(group_perimeter) # This will collect ALL the groups of perimeters in the current layer.
                    
                    elif knife_activated:
                        if len(group_loop) > 0:
                            group_loop = []
                            group_perimeter.append(group_loop)
                    elif not knife_activated:
                        group_loop.append(myline)


                else: # When it layers to be ignored:
                    # This Perimiter is part of a Layer that should NOT be modified. Just append:
                    if myline is not None:
                        buffer_lines.append(myline)



            # OrcaSlicer Layer-Change while not 'nesting' Internal Perimeters problem
            if feature.layer_change and feature.current_type=="internal_perimeter" and len(deffered_perimeters) > 0:
                layer_changed_during_internal_perimeter = True



            #
            # Processing Last Buffered Perimeter:
            #
            if feature.justleft_internal_perimeter or (layer_changed_during_internal_perimeter):
                #
                #   When it finishes receiving "Internal Perimeter" Gcode,
                #   it will then process the loops data structure
                #   On a 5 perimeter print: 
                #       Out, 4, 3, 2, 1, Infill   will become:
                #       Out,    3,    1, Infill   -- at the original height
                #            4,    2,             -- half layer higher.
                #
                #   On a 4 perimeter print:
                #       Out, 3, 2, 1, Infill   will become:
                #       Out,    2,    Infill   -- at the original height
                #            3,    1,          -- half layer higher.
                # 

                knife_activated = False
                myline.previous = previous_state
                myline.current  = current_state

                # if logger.isEnabledFor(logging.DEBUG):
                #     logger.debug(f"deffered_perimeters: len({len(group_perimeter)})" )

                # Pop-out empty loop groups from the list
                while group_perimeter and len(group_perimeter[-1]) == 0: # TODO: revise if it still occurs (it was rare)
                    group_perimeter.pop() 

                if len(group_perimeter) > 0:

                    ## VERY HELPFUL DEBUG LINE: Shows the lines grouped in LOOPS:
                    # if logger.isEnabledFor(logging.INFO):
                    #     #logger.debug(f"group_perimeter: {len(group_perimeter)}" )
                    #     logger.info(brick_dump("group_perimeter", group_perimeter, {"gcode"}))
                    #     pass
     
                    ### Loop Depth detection (including loops that are orphaned - and surrounding holes)
                    moving_sequence = BrickLayersProcessor.calculate_loop_depth(group_perimeter)
    
                    loop_contour_cache = {}
                    if not self.justcalculate:
                        for pos, to_move in enumerate(moving_sequence):
                            candidate_loop = group_perimeter[pos]
                            if to_move and self.loop_fits_next_layer(candidate_loop):
                                is_contoured = (
                                    self.z_contouring_enabled
                                    and BrickLayersProcessor.loop_has_z_contouring(candidate_loop, feature.z)
                                )
                                loop_contour_cache[id(candidate_loop)] = is_contoured
                                if not is_contoured:
                                    temp_list.append(candidate_loop)
                                    continue
                            kept_loops.append(candidate_loop)

                        group_perimeter[:] = temp_list # puts back the loops that will be moved up
                        temp_list.clear()
                    else :
                        kept_loops[:] = group_perimeter

                    kept_loops[:] = [loop for loop in kept_loops if loop]

                    # Reinsert the Loops that should remain at the normal height, but with an applied extrusion multiplier:
                    if len(kept_loops) > 0:

                        concentric_group = 0
                        previous_concentric_group = 0
                        previous_loop = None
                        last_kept_line = None
                        last_calculated_state = None
                        
                        for loop_index, kept_loop in enumerate(kept_loops):
                            is_first_loop = (loop_index == 0)
                            loop_is_contoured = loop_contour_cache.get(id(kept_loop))
                            if loop_is_contoured is None:
                                loop_is_contoured = (
                                    self.z_contouring_enabled
                                    and BrickLayersProcessor.loop_has_z_contouring(kept_loop, feature.z)
                                )

                            if loop_is_contoured:
                                first_line = kept_loop[0]
                                if is_first_loop:
                                    buffer_lines.append(from_gcode(feature.internal_perimeter_type))
                                    buffer_lines.append(from_gcode(f"{feature.const_layer_height}{feature.height}\n"))
                                buffer_lines.extend(
                                    self.travel_to(
                                        first_line.previous,
                                        simulator,
                                        feature,
                                        previous_loop,
                                        first_line.previous if previous_loop is None else None,
                                        first_line.previous.z,
                                        first_line.object.name if first_line.object is not None else None,
                                    )
                                )
                                if not first_line.previous.relative_extrusion:
                                    buffer_lines.append(from_gcode("M82 ; BRICK: Preserve Z-contoured extrusion mode\n"))
                                    buffer_lines.append(from_gcode(f"G92 E{first_line.previous.e} ; BRICK: Preserve Z-contoured extrusion position\n"))
                                else:
                                    buffer_lines.append(from_gcode("M83 ; BRICK: Preserve Z-contoured extrusion mode\n"))
                                buffer_lines.extend(kept_loop)
                                if not kept_loop[-1].current.relative_extrusion:
                                    buffer_lines.append(from_gcode("M82 ; BRICK: Restore Z-contoured extrusion mode\n"))
                                    buffer_lines.append(from_gcode(f"G92 E{kept_loop[-1].current.e} ; BRICK: Restore Z-contoured extrusion position\n"))
                                previous_loop = kept_loop
                                last_kept_line = kept_loop[-1]
                                continue

                            for line_index, kept_line in enumerate(kept_loop):
                                is_first_line = (line_index == 0)

                                concentric_group = kept_line.concentric_group

                                if is_first_loop and is_first_line:
                                    xy_line_to_adjust = self.last_noninternalperimeter_xy_line
                                    if xy_line_to_adjust is not None and not xy_line_to_adjust.current.is_extruding:
                                        # This was breaking in some cases
                                        #xy_line_to_adjust.gcode = f"G1 X{kept_line.previous.x} Y{kept_line.previous.y} F{int(simulator.travel_speed)} ; BRICK: Travel Fix Level\n"
                                        route = self.find_travel_route(
                                            xy_line_to_adjust.previous,
                                            kept_line.previous,
                                            kept_line.object.name if kept_line.object is not None else None,
                                        ) if xy_line_to_adjust.previous is not None else None
                                        if route and len(route) > 1:
                                            xy_line_to_adjust.update_xy(*route[1])
                                            command = xy_line_to_adjust.gcode.partition(";")[0].rstrip()
                                            xy_line_to_adjust.gcode = f"{command} ; BRICK: Orca Travel Waypoint\n"
                                            extra_moves = self._travel_waypoint_moves(route[2:], simulator)
                                            buffer_lines.extend(extra_moves)
                                            if extra_moves:
                                                self.last_internalperimeter_xy_line = extra_moves[-1]
                                        else:
                                            xy_line_to_adjust.update_xy(kept_line.previous.x, kept_line.previous.y)
                                        self.last_noninternalperimeter_xy_line = None
                                        #buffer_lines.append(from_gcode(f"G1 Z{feature.z} F{int(simulator.travel_speed)} ; BRICK: Z-Hop Down\n"))
                                    buffer_lines.append(from_gcode(feature.internal_perimeter_type))
                                    buffer_lines.append(from_gcode(f"{feature.const_layer_height}{feature.height}\n"))

                                if is_first_loop and is_first_line and not kept_line.current.relative_extrusion:
                                    # If the gcode was using absolute extrusion, insert an M83 for Relative Extrusion
                                    buffer_lines.append(from_gcode("M83 ; BRICK: Change to Relative Extrusion\n"))


                                if is_first_line:
                                    # Creates a Movement to reposition the head in the correct initial position:
                                    if previous_loop is not None:
                                        buffer_lines.extend(self.travel_to(kept_line.previous, simulator, feature, previous_loop, None, feature.z, kept_line.object.name if kept_line.object is not None else None))
                                        #buffer_lines.extend(self.travel_to(kept_line.previous, simulator, feature, None, kept_line.previous, feature.z))
                                        pass
                                    else:
                                        #buffer_lines.append(from_gcode(f"G1 X{kept_line.previous.x} Y{kept_line.previous.y} F{int(simulator.travel_speed)} ; BRICK: Travel\n")) # Simple Move
                                        #buffer_lines.append(from_gcode(f"G1 F{int(kept_line.previous.f)} ; BRICK: Feed Rate\n")) # Simple Feed
                                        buffer_lines.extend(self.travel_to(kept_line.previous, simulator, feature, None, kept_line.previous, feature.z, kept_line.object.name if kept_line.object is not None else None))
                                    # Enforce the Original Feed Rate of the Loop:
                                    buffer_lines.append(from_gcode(f"G1 F{int(kept_line.previous.f)} ; BRICK: Feed Rate\n"))


                                
                                # Here the actual internal perimeter line is added, with a calculated multiplier:
                                calculated_line = BrickLayersProcessor.new_line_from_multiplier(kept_line, extrusion_multiplier)
                                buffer_lines.append(calculated_line)

                            last_kept_line = kept_line
                            last_calculated_state = calculated_line.current

                            previous_loop = kept_loop
                        
                            previous_concentric_group = concentric_group  # allows to identify when should RETRACT to another non-concentric region of the perimeter 

                        if last_kept_line is not None and not last_kept_line.current.relative_extrusion and last_calculated_state is not None:
                            # If the gcode was using absolute extrusion, insert an M82 to return to Absolute Extrusion
                            buffer_lines.append(from_gcode("M82 ; BRICK: Return to Absolute Extrusion\n"))
                            # Resets the correct absolute extrusion register for the next feature:
                            buffer_lines.append(from_gcode(f"G92 E{myline.previous.e} ; BRICK: Resets the Extruder absolute position\n"))
                        if last_calculated_state is not None:
                            self.last_internalperimeter_state = last_calculated_state
                        elif last_kept_line is not None:
                            self.last_internalperimeter_state = last_kept_line.current
                        #if  myline.previous.width != kept_line.current.width:
                        buffer_lines.append(from_gcode(f"{simulator.const_width}{myline.previous.width}\n"))   # For the Preview
                        buffer_lines.append(from_gcode(f"{feature.const_layer_height}{feature.height:.2f}\n")) # For the Preview




                        # Clear the structure for deffered perimeters, ready for the next Perimeter:
                        kept_loops.clear() # Just to be sure, clear at the end

                if self.should_process_layer(
                    feature.layer,
                    layers_to_ignore,
                    myline.object.name if myline.object is not None else None,
                ):
                    # Generates a movement to where the next feature should begin, based on the state calculated from simulating the state:
                    start_state = self.last_internalperimeter_state
                    if start_state is None:
                        start_state = self.last_noninternalperimeter_state
                    if start_state is None:
                        start_state = previous_state
                    buffer_lines.extend(
                        self._cached_travel_moves(
                            start_state,
                            myline.previous,
                            simulator,
                            myline.object.name if myline.object is not None else None,
                        )
                    )
                    buffer_lines.append(from_gcode(f"G1 F{int(myline.previous.f)} ; BRICK: Feed Rate\n")) # Simple Feed
            
                if special_accel_command:
                    # Centauri Carbon, FLSUN, BambuLab... have special commands that must be preserved before ;TYPE: External perimeter
                    buffer_lines.append(special_accel_command)
                    special_accel_command = None


            #
            #   When it reaches a "Layer Change" Gcode:
            #   (or the "Custom" close to the end of the file, after evething was alrady 'printed')
            #
            if feature.layer_change or (feature.current_type == "Custom" and feature.just_changed_type and current_state.z > 0):
                # A Layers is about to finish! (or it will be the end of the print: 'Custom', with a z greater than zero)
                myline.previous = previous_state
                myline.current = current_state

                # Makes the very last layer 'flatter' (no brick) in a very hacked way!!!!
                if (feature.current_type == "Custom" and current_state.z > 0):
                    feature.z = feature.z - feature.height/2
                    extrusion_multiplier = extrusion_multiplier / 2

                if not self.justcalculate:
                    self.generate_deffered_perimeters(myline, deffered_perimeters, extrusion_multiplier, extrusion_multiplier_preview, feature, simulator, buffer_lines)

                if feature.current_type == "external_perimeter":
                    # EDGE Case of the external perimeter continuing from the previous layer...
                    # since we just created an internal_perimeter artificiall, needs to restore the preview for an external perimeter again:
                    buffer_lines.append(from_gcode(feature.external_perimeter_type))
                    # TODO: needs more studying...
                    pass

                # For Verbosity 1 and 2 we update the progress when layers change
                if verbosity == 1 or verbosity == 2:
                    self.update_progress(bytes_received, "", line_number, feature.layer)

                # Write all the buffered lines to the file: #OLD WAY
                #outfile.writelines([gcodeline.to_gcode() for gcodeline in buffer_lines]) #OLD WAY
                # Generator way:
                if not self.yield_objects:
                    yield from (gcodeline.to_gcode() for gcodeline in buffer_lines if gcodeline is not None)
                else:
                    yield from (buffer_line for buffer_line in buffer_lines if buffer_line is not None)
                buffer_lines.clear()

                # Clear the structure for deffered perimeters, ready for the next Layer:
                deffered_perimeters.clear()
                buffer_lines.clear()

            #
            #   All the lines will go through here (except the Internal Perimeter ones)
            #   Being appended to the buffer one by one
            #   (layer changes write the buffer to the output file)
            #
            if not feature.internal_perimeter:
                # Adds all the normal lines to the buffer:
                if myline is not None:
                    buffer_lines.append(myline)

                self.last_noninternalperimeter_state = current_state
                if simulator.moved_in_xy:
                    myline.previous = previous_state
                    myline.current = current_state
                    self.last_noninternalperimeter_xy_line = myline

            # Fixes a nasty non-related preview glitch on OrcaSlicer and BambuStudio Preview
            # Doesn't change anything on actual printing. Just making the preview pretty.
            if feature.current_type in ["Internal Bridge", "Ironing", "Bridge", "Sparse infill"] and line.startswith(feature.DEF_LAYER_HEIGHTS):
                myline.gcode = f"{feature.const_layer_height}{feature.height}\n"
            if feature.just_changed_type and feature.current_type in ["Internal Bridge", "Ironing", "Bridge", "Sparse infill"]:
                buffer_lines.append(from_gcode(f"{feature.const_layer_height}{feature.height}\n"))

            # Exception for pretty visualization on PrusaSlicer and OrcaSlicer preview:
            # Forces a "Width" after an External Perimeter begins, to make them look like they actually ARE.
            if feature.justgotinside_external_perimeter: # SURE: WITHOUT this width, the preview gets very ugly from continuing with wrong widths
                if simulator.const_width is not None:
                    buffer_lines.append(from_gcode(f"{simulator.const_width}{current_state.width}\n"))

            # After every line simulation, keeps a copy as "previous" state:
            previous_state = current_state


        if verbosity == 1 or verbosity == 2:
            self.update_progress(bytes_received, "", line_number, feature.layer)
        if verbosity == 3:
            str_feature = f"{feature.current_type:<20}"[:20]
            self.update_progress(bytes_received, f"Feature: {str_feature} GCode:{line}", line_number, feature.layer)
        if not self.yield_objects:
            yield from (gcodeline.to_gcode() for gcodeline in buffer_lines)
        else:
            yield from buffer_lines
        kept_loops.clear()
        group_perimeter.clear()
        deffered_perimeters.clear()
        buffer_lines.clear()

        #logger.debug("Finished.")


# I might ditch this to using Python's Logger for errors on a separate file...
def error_log(message, details):
    import os
    import platform
    from datetime import datetime, timezone

    error_log   = "bricklayers_error_log.txt"
    script_dir  = os.path.dirname(os.path.abspath(__file__))
    error_log_path = os.path.join(script_dir, error_log)
    python_imp = platform.python_implementation()
    python_ver = platform.python_version()
    os_info    = f"{platform.system()} {platform.release()}"
    timestamp  = datetime.now().astimezone().isoformat()

    with open(error_log_path, "a", encoding="utf-8") as f:
        f.write("\n" * 2)
        f.write("=" * 50 + "\n")
        f.write(f"🕒 {timestamp}\n")
        f.write(f"💥 {message}\n")
        f.write(f"   BrickLayers.py {__version__}\n")
        f.write(f"   Python Interpreter: {python_imp}\n")
        f.write(f"   Python Version: {python_ver}\n")
        f.write(f"   OS: {os_info}\n\n")
        f.write(details)



def main():
    import argparse
    import tempfile
    import platform
    import shutil
    import os
    import sys
    import time


    def human_readable_size(size_bytes):
        """Converts bytes to a human-readable format (e.g., 4.2MB, 670kB)."""
        units = ["B", "kB", "MB", "GB", "TB"]
        size = float(size_bytes)
        for unit in units:
            if size < 1024:
                return f"{size:.1f}{unit}"
            size /= 1024
        return f"{size:.1f}PB"  # Edge case for extremely large sizes


    #
    #   Displaying Progress in the Terminal, for CLI Usage:
    #
    def get_terminal_width():
        """Get terminal width dynamically, defaulting to 80."""
        return shutil.get_terminal_size((80, 20)).columns

    def supports_ansi():
        """Detect if the terminal supports ANSI colors."""
        return sys.platform != "win32" or "WT_SESSION" in os.environ or "PYCHARM_HOSTED" in os.environ or os.environ.get("TERM_PROGRAM") == "vscode"

    if supports_ansi(): # ANSI escape codes for colors
        RED = "\033[31m"
        WHITE = "\033[37m"
        RESET = "\033[0m"
    else:
        RED = WHITE = RESET = ""  # No colors on unsupported terminals

    first_update = True  # Ensures first print behaves correctly
    input_file_size = 0 # Must know the size of the file in order to show progress correctly
    previous_progress = 0

    def update_progress(progress_data: dict):
        """Displays progress, numeric stats, and the last line read without scrolling."""
        nonlocal first_update, input_file_size, previous_progress, final_output_file

        # Unpack all values from dictionary
        bytesprocessed, text, linecount, layercount, verbosity = (
            progress_data.get(key, 0) for key in ["bytesprocessed", "text", "linecount", "layercount", "verbosity"]
        )

        progress = int((bytesprocessed / input_file_size) * 100)
        # if progress == previous_progress:
        #     return

        progress %= 101  # Auto-reset at 100%
        
        term_width = get_terminal_width()
        bar_width = term_width - 11  # Adjust width for text space
        filled = int(progress / 100 * bar_width)

        bar_color = RED if progress < 100 else WHITE
        bar = f"{bar_color}#{RESET}" * filled + "-" * (bar_width - filled)

        if not first_update:
            sys.stdout.write("\033[F\033[K" * 3)  # Move up and clear previous lines
        else:
            first_update = False  # Prevents scrolling on the first print

        size = human_readable_size(input_file_size)

        # Print updated progress info
        clean_text = text[:term_width - 10].rstrip("\n")
        sys.stdout.write(f"\r[{bar}] {progress:.2f}%\n")  # Progress Bar
        sys.stdout.write(f"Original Size: {size}  Layers: {layercount}  Lines: {linecount}\n")  # Stats
        sys.stdout.write(f"{clean_text}\n")  # G-code line

        # If progress reaches 100% and verbosity is enabled, clear the last three lines
        if progress == 100 and verbosity == 1:
            sys.stdout.write("\033[F\033[K" * 3)  # Move up and clear the last three lines
            sys.stdout.write(f"{final_output_file}\n")
            sys.stdout.write(f"Original Size: {size}  Layers: {layercount}  Lines: {linecount}\n")  # Stats

        previous_progress = progress
        sys.stdout.flush()


    def update_progress_print(progress_data: dict):
        """Demonstration of getting the progress without changing the processor"""
        global input_file_size
        print(int(progress_data["bytesprocessed"] / input_file_size * 100))


    class ErrorLoggingArgumentParser(argparse.ArgumentParser):
        def error(self, message):
            sys.stderr.write(f"\n💥 BrickLayers error: {message}\n\n")
            self.print_usage(sys.stderr)
            sys.stderr.write("\nSee 'bricklayers_error_log.txt' for details.\n")
            error_log("Argument parsing error", message)
            sys.exit(2)

    # Auxiliar Functions to Ignore a list of Layers
    def parse_ignore_layers_from_to(value_list):
        # Converts a list of numbers into tuples of (start, end).
        if len(value_list) % 2 != 0:
            raise argparse.ArgumentTypeError("The -ignoreLayersFromTo argument must have an even number of values (pairs).")

        return [(value_list[i], value_list[i + 1]) for i in range(0, len(value_list), 2)]

    def expand_ranges(ranges):
        """Expands (start, end) tuples into a list of individual numbers."""
        expanded = set()
        for start, end in ranges:
            expanded.update(range(start, end + 1))  # Include both start and end
        return expanded

    def nonnegative_int(value):
        parsed = int(value)
        if parsed < 0:
            raise argparse.ArgumentTypeError("The value must be zero or greater.")
        return parsed


    parser = ErrorLoggingArgumentParser(
        description=f"""\
BrickLayers by Geek Detour  ({__version__})
Post-process GCode for BrickLayers Z-shifting with extrusion adjustments.
https://github.com/GeekDetour/BrickLayers

Argument names are case-insensitive, so:
- outputFile, -OUTPUTFILE, and -outputfile all work.

""",
    formatter_class=argparse.RawTextHelpFormatter,
    add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="Show this help message and exit.\n\n")
    parser.add_argument("-v", "--version", action="version", version=f"Brick Layers by Geek Detour {__version__}")
    parser.add_argument("input_file", 
                         help="\nPath to the input G-code file\n\n")
    parser.add_argument("-outputFile", 
                         help="\nPath to create a separate modified G-code file\n"
                                "Useful for converting files already on disk\n\n"
                                "If not specified, the input file content is overwritten\n"
                                "(which is how it works with a Slicer; it uses only the input_file)\n\n", default=None)
    parser.add_argument("-outputFilePostfix", nargs="?", const="_brick", default=None, 
                        help="\nIf -outputFile is not provided, the original filename is used with an appended suffix.\n"
                             "'_brick' is the default if used without a value\n\n"
                             "Example:\n"
                             "python bricklayers.py 3dbenchy.gcode -outputFilePostfix\n"
                             " -> Saves as '3dbenchy_brick.gcode'\n\n")
    parser.add_argument("-outputFolder",
                    help="\nSpecify a folder to save the modified G-code file.\n"
                         "If used with -outputFile, this option is ignored.\n"
                         "If used with -outputFilePostfix, the new filename is placed inside this folder.\n"
                         "If used alone, the original filename is used but saved in this folder.\n\n"
                         "Example:\n"
                         "python bricklayers.py 3dbenchy.gcode -outputFolder ./modified\n"
                         " -> Saves as './modified/3dbenchy.gcode'\n\n"
                         "python bricklayers.py 3dbenchy.gcode -outputFolder ./modified -outputFilePostfix\n"
                         " -> Saves as './modified/3dbenchy_brick.gcode'\n\n",
                    default=None)
    parser.add_argument("-extrusionMultiplier", type=float, default=1.05,
                        help="\nExtrusion multiplier for first layer\n"
                             "Default: 1.05x\n\n")
    parser.add_argument("-startAtLayer", type=int, default=3, 
                        help="\nPreserves the first layers\n"
                             "(default: 3). Set to 1 to start from the very first layer\n\n")
    parser.add_argument("-ignoreLayers",       type=int, nargs="*", default=[], 
                        help="\nList of individual layers to ignore.\n"
                             "Example:\n"
                             "-ignoreLayers 10 15 21\n\n")
    parser.add_argument("-ignoreLayersFromTo", type=int, nargs="*", default=[], 
                        help="\nPairs of 'start' and 'end' layers to ignore.\n"
                             "Examples:\n"
                             "-ignoreLayersFromTo 1 10 40 43\n"
                             " ignores layers 1 to 10 and also from 40 to 43\n\n"
                             "-ignoreLayersFromTo 1 5 10\n"
                             " generates an error\n\n")
    parser.add_argument("-ignoreTopLayers", type=nonnegative_int, default=0,
                        help="\nPreserves this many final layers of each object/instance.\n"
                             "Default: 0\n\n")
    parser.add_argument("-enabled", type=int, choices=[0, 1], default=1, 
                        help="\nOptions:\n"
                               "0: Disable\n"
                               "1: Enable (default)\n\n")
    parser.add_argument("-verbosity",  type=int, choices=[0, 1, 2, 3], default=2, 
                        help="\nOptions:\n"
                               "0: No Output\n"
                               "1: Just Filenames\n"
                               "2: Progress (default)\n"
                               "3: Progress all lines, a bit slower\n\n")
    parser.add_argument("-noHeader", action="store_true",
                        help="\nSkip adding BrickLayers header to your G-code\n"
                               "Recommended only for automation\n"
                               "(header is helpful for debugging)\n\n")
    parser.add_argument("-noLogging", action="store_true",
                        help="\nDisables any Logging from BrickLayers\n"
                               "(NOT FULLY IMPLEMENTED YET)\n\n")

    args = parser.parse_args()

    # Create a case-insensitive argument dictionary (keys are lowercase, values stay unchanged)
    args_dict = {k.lower(): v for k, v in vars(args).items()}  # Preserve user-provided values


    if not args_dict["nologging"]:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        log_file_path = os.path.join(script_dir, "bricklayers_log.txt")
        logging.basicConfig(
            filename=log_file_path,
            filemode="a", # change to "w" if you only want to see the latest run.
            level=logging.DEBUG,
            format="%(asctime)s - %(message)s"
        )


    error_marker = "❌ Error: " if sys.stderr.encoding.lower() == "utf-8" else "[ERROR] "

    def gcode_opener(path, flags):
        with open(path, "rb") as f:  # Open in binary mode
            header = f.read(4)  # Read the first 4 bytes
        if header == b"GCDE":  # Use byte-string for direct comparison
            print(f"{error_marker}The file '{path}' is a binary G-code file, which is not supported. Disable Binary G-code in your slicer settings.", file=sys.stderr)
            error_log("Binary G-code file", path)
            sys.exit(1)  # Exit immediately
        return os.open(path, flags)  # Open the file descriptor only if valid


    # Only process the file if Brick Layers if enabled
    if args_dict["enabled"] > 0:


        input_file = args_dict["input_file"]

        # Detect if the input file is in a temp directory (Windows 11 adjusted)
        normalized_input_file = input_file.replace("\\", "/").lower()  # Normalize slashes for consistency

        # Detect if the input file is in a temp directory
        # We are implying the script is being used by the Slicer, not a command line
        is_uploading = any(tmp in normalized_input_file for tmp in [
            "/tmp/",
            "/temp/",
            "/appdata/local/temp",
            "/temp."
        ])

        # Convert -ignoreLayersFromTo list into tuples of 2
        ignore_ranges = parse_ignore_layers_from_to(args.ignoreLayersFromTo)

        # Expand ranges into a set of individual layers
        expanded_ignore_layers = expand_ranges(ignore_ranges)

        # Merge both ignoreLayers and expanded range layers into a single set
        final_ignored_layers = sorted(set(args.ignoreLayers) | expanded_ignore_layers)  # Union of both sets

        # Determine output file name
        is_temp_file = False
        output_folder = args_dict["outputfolder"]  # New argument
        output_file = args_dict["outputfile"]
        postfix = args_dict["outputfilepostfix"]

        # STRICT VALIDATION: Ensure outputFolder exists and is a directory
        if output_folder:
            if not os.path.exists(output_folder) or not os.path.isdir(output_folder):
                print(f"{error_marker}The specified output folder '{output_folder}' does not exist or is not a valid directory.", file=sys.stderr)
                sys.exit(1)  # Exit immediately

        if output_file:
            # If user provided -outputFile, use it directly and ignore -outputFilePostfix and -outputFolder
            final_output_file = output_file
        else:
            # Extract base name and extension from input file
            base_name, ext = os.path.splitext(os.path.basename(input_file))

            if postfix:
                # Append the postfix to the filename if provided
                base_name += postfix

            final_output_file = f"{base_name}{ext}"

            if output_folder:
                # Save modified file inside the specified output folder
                final_output_file = os.path.join(output_folder, final_output_file)
            else:
                # Save in the same directory as input_file
                final_output_file = os.path.join(os.path.dirname(input_file), final_output_file)

        # If no outputFile or outputFilePostfix was specified, create a temporary file
        if not output_file and not postfix:
            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".gcode")
            final_output_file = temp_file.name
            is_temp_file = True

        # FINAL VALIDATION: Ensure `final_output_file` is correctly assigned
        if final_output_file is None:
            print(f"{error_marker} Output file could not be determined! Check your arguments.", file=sys.stderr)
            sys.exit(1)


        if is_uploading:
            verbosity = 0
        else:
            verbosity = args_dict["verbosity"]

        if verbosity == 1:
            print(input_file)


        # Setting up the BrickProcessor:
        processor = BrickLayersProcessor(
            extrusion_global_multiplier=args_dict["extrusionmultiplier"],
            start_at_layer=args_dict["startatlayer"],
            layers_to_ignore=final_ignored_layers,
            verbosity=verbosity,
            top_layers_to_ignore=args_dict["ignoretoplayers"],
        )
        processor.experimental_arcflick = False
        processor.set_progress_callback(update_progress)  # Full-fledged terminal progress indicator
        #processor.set_progress_callback(update_progress_print) # Super simple progress-indicator example


        # Detect interpreter
        python_imp = platform.python_implementation()
        python_ver = platform.python_version()
        os_info    = f"{platform.system()} {platform.release()}"
        IS_CPYTHON = python_imp == "CPython"
        IS_PYPY    = python_imp == "PyPy"

        # !! HEADER PRIVACY CONCERNS !!
        #
        # Certain information is very useful for debugging
        # but could accidentally expose sensitive user data:
        #
        # - Interpreter Path: Can reveal usernames or computer-specific info
        # - Script Arguments: Might contain file paths or other sensitive details
        # - Input/Output Filenames: May identify personal projects or users
        #
        # DO NOT add sensitive information to the header.
        # Keep the following list minimal, generic, and privacy-safe:
        header_info = {
            "Script Version"       : __version__,
            "Python Interpreter"   : python_imp,
            "Python Version"       : python_ver,
            "OS"                   : os_info,
            "Input Source"         : "Slicer" if is_uploading else "Command Line",
            "Starting at Layer"    : args_dict["startatlayer"],
            "Ignored Layers"       : final_ignored_layers,
            "Ignored Top Layers"   : args_dict["ignoretoplayers"],
            "Extrusion Multiplier" : args_dict["extrusionmultiplier"]
        }
        processor.set_header_info(header_info)
        processor.enable_header = not args_dict["noheader"]

        if verbosity > 1:
            import io
            if os.name == "nt":
                import ctypes
                kernel32 = ctypes.windll.kernel32
                kernel32.SetConsoleOutputCP(65001)  # Force UTF-8 Code Page
                sys.stdout.reconfigure(encoding="utf-8")
                sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
                sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

            # Output Parameters to be used:
            print("\n")
            print(f"▁▃▅▆ Brick Layers ▆▅▃▁  ({__version__})\n")
            print(" Input File:           ", input_file)
            print(" Output File:          ", final_output_file)
            print(" Extrusion Multiplier: ", args_dict["extrusionmultiplier"])
            print(" Layer to Start:       ", args_dict["startatlayer"])
            print(" Layers to Ignore:     ", final_ignored_layers)
            print(" Top Layers to Ignore: ", args_dict["ignoretoplayers"])
            print(" Enabled:              ", args_dict["enabled"])
            print(" Verbosity:            ", args_dict["verbosity"])
            print(" Include Header:       ", "No" if args_dict["noheader"] else "Yes")
            print(" Logging:              ", "No" if args_dict["nologging"] else "Yes")
            print(" Python Interpreter:   ", python_imp)
            print(" Python Version:       ", python_ver)
            print(" OS:                   ", os_info)
            print("\n")

        logger.debug(input_file)
        logger.debug(final_output_file)

        input_file_size = os.path.getsize(input_file)

        with open(input_file, 'r', encoding="utf8", newline="", opener=gcode_opener) as envelope_file:
            processor.surface_envelopes = processor.collect_surface_envelopes(envelope_file)
        if processor.infill_first_enabled:
            print(
                "[WARNING] BrickLayers skipped because OrcaSlicer's 'Print infill first' is enabled. "
                "Disable that setting to use BrickLayers.",
                file=sys.stderr,
            )

        if verbosity > 0:
            # Setup optional memory tracking
            if IS_CPYTHON:
                import tracemalloc
                tracemalloc.start()
            else:
                tracemalloc = None  # No-op for PyPy, Jython, etc.
            # Start timing
            start_time = time.time()

        # print(input_file)
        # print(final_output_file)

        # Open the input and output files using Generators:
        with open(input_file, 'r', encoding="utf8", newline="", opener=gcode_opener) as infile, open(final_output_file, 'w', encoding="utf-8", newline="\n") as outfile:
            # Pass the file generator (line-by-line) to process_gcode
            gcode_stream = (line for line in infile)  # Efficient generator

            # Process G-code using the generator
            processed_gcode = processor.process_gcode(gcode_stream)  # Generator output

            # Write processed G-code to the output file
            for processed_line in processed_gcode:
                if processed_line is not None: # TODO: why does some people get a None line?! 
                    outfile.write(processed_line)
    

        # If using a temporary file, replace the original input_file
        if is_temp_file:
            MAX_RETRIES = 10  # Number of times to retry
            WAIT_TIME = 0.2   # Time in seconds between retries
            for attempt in range(MAX_RETRIES):
                try:
                    shutil.move(final_output_file, input_file)  # Replace original file with modified G-code
                    break  # If successful, exit the loop
                except Exception:
                    try:
                        with open(final_output_file, "r", encoding="utf-8", newline="") as temp_f, open(input_file, "w", encoding="utf-8", newline="\n") as input_f:
                            input_f.write(temp_f.read())
                        break  # If successful, exit the loop
                    except Exception:
                        print(f"⚠️ Write failed, retrying in {WAIT_TIME} sec...", file=sys.stderr)
                        time.sleep(WAIT_TIME)  # Wait before retrying
            else:
                print("ERROR: Could not output the file after multiple attempts.")
                sys.exit(1)  # Exit with error if all retries fail


        if verbosity > 0:

            end_time = time.time()
            elapsed_time = end_time - start_time

            if IS_CPYTHON and tracemalloc:
                current, peak = tracemalloc.get_traced_memory()
                print(f"Peak memory usage: {peak / 1024 / 1024:.2f} MB")
            elif IS_PYPY:
                try:
                    import resource
                    rusage = resource.getrusage(resource.RUSAGE_SELF)
                    if platform.system() == "Darwin":
                        print(f"Memory usage (from resource): {rusage.ru_maxrss / 1024 / 1024:.2f} MB")  # macOS fix
                    else:
                        print(f"Memory usage (from resource): {rusage.ru_maxrss / 1024:.2f} MB")  # Linux
                except (ImportError, AttributeError):
                    #print("Memory reporting not available for PyPy on this platform.")
                    pass

            print(f"Execution time: {elapsed_time:.2f} seconds")
            print("\n")


    else:
        print("⚠️ Brick Layers is disabled (-enabled 0). No modifications applied.")


if __name__ == "__main__":
    import sys

    try:
        main()
    except Exception:
        tb = traceback.format_exc()  # Capture immediately

        # Print full traceback to screen
        print(f"\n💥 Unexpected runtime error!\n\n", file=sys.stderr)
        print(tb, file=sys.stderr)
        print(f"\nSee 'bricklayers_error_log.txt' for a saved copy.", file=sys.stderr)
        error_log("Unexpected runtime error!", tb)
        sys.exit(1)
