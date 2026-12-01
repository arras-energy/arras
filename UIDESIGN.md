# User Interface Design

The UI is based on the `eudoxys/ppedit` package with the following changes:

1. The top bar contains the branding on the left, followed by the project name text window and the current projects folder dropdown where all projects are stored, followed by the `Undo` and `Redo` buttons, and finally the `Exit` button on the far right edge, leaving space for the module selection dropdown and any top-bar controls exported by the module UI.

2. The `ppedit` top-bar `New`, `Open`, `Save`, and `Save As` controls are moved to the `Project` tab (see below).

3. A new dropdown to select an active module is added to the right of `Redo` button. The dropdown also contain a button at the bottom to install a module.

4. The left-most tab on the tab bar is the `Project` tab. In addition to the buttons moved from the top bar, the project pages contains a module manager to install and remove modules from the project. If a user attempts to remove a module when the project contains objects that require it, a dialog is raised with confirmation that those objects and those that depend on them can all be deleted. When confirm the affected objects are all deleted from the model.

5. Add all the tabs exported by the active module's editor between the `Project` and the `Results` and display their corresponding page when selected.

6. Add all the solvers button/dropdowns exported by the active module to the right of the active module select dropdown on the top bar.
