"""Optional web-UI integration for ShiftMule.

ShiftMule itself stays a CLI with greppable on-disk artifacts. This package
renders configuration for an *external* UI (Semaphore) that fronts the
``shiftmule`` CLI, so adopting a UI never turns endpoints into agents or moves
shiftmule's own state into a database.
"""
