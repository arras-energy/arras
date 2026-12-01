# User Interface Design

The UI is based on the `eudoxys/ppedit` package with the following changes:

1. The top bar contains on the branding, the project name text window and work folder dropdown, the `Undo` and `Redo` buttons, and the `Exit` button.
2. The `New`, `Open`, `Save`, and `Save As` buttons are moved to the `Project` tab (see below).
3. A new dropdown to select an active module is added to the right of `Redo` button.
4. Keep the `Exit` button on the far right side of the top bar.
5. The left-most tab on the tab bar is the `Project` tab. In addition to the buttons moved from the top bar, the project pages contains a module manager to install and remove modules from the project. If a user attempts to remove a module when the project contains objects that require, a dialog is raise with confirmation that the objects should also be deleted, as well as all object that depend on them.
6. Add all the tabs exported by the active module's editor betwween the `Project` and the `Results` and display their corresponding page when selected.
7. Add all solvers button/dropdowns exported by the active module to the right of the active module select dropdown on the top bar
