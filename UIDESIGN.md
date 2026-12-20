# User Interface Design

The UI is based on the `eudoxys/ppedit` package with the following changes:

1. The top bar contains the branding on the left, followed by the project name text window and the current projects folder dropdown where all projects are stored, followed by the `Undo` and `Redo` buttons, and finally the `Exit` button on the far right edge, leaving space for the module selection dropdown and any top-bar controls exported by the module UI.

2. The `ppedit` top-bar `New`, `Open`, `Save`, and `Save As` controls are moved to the `Project` tab (see below).

3. A new dropdown to select an active module is added to the right of `Redo` button. The dropdown also contain a button at the bottom to install a module.

4. The left-most tab on the tab bar is the `Project` tab. In addition to the buttons moved from the top bar, the project pages contains a module manager to install and remove modules from the project. If a user attempts to remove a module when the project contains objects that require it, a dialog is raised with confirmation that those objects and those that depend on them can all be deleted. When confirm the affected objects are all deleted from the model.

5. Add all the tabs exported by the active module's editor between the `Project` and the `Results` and display their corresponding page when selected.

6. Add all the solvers button/dropdowns exported by the active module to the right of the active module select dropdown on the top bar.

## Clarifications (maintainer, 2026-12-01)

7. The `New`, `Open`, `Save`, and `Save As` buttons on the `Project` tab act on the project: `New` creates a project, `Open` opens another project of the projects folder, `Save` saves the models of every open module editor, and `Save As` copies the project under a new name.

8. Module editors are no longer opened directly from the command line (`arras --edit FILE` is removed); they open only in the Arras Energy page.

9. The `Results`, `Issues`, `Agent`, and `Settings` tabs remain in Arras. Modules update `Results` and `Issues` through the data they send after loads, saves, solves, etc. When a module is selected, the `Settings` page shows the module-specific settings above the standard settings, which include all the module's globals, all units used by classes in the module, data import settings, and agent settings.

10. Removing a module deletes the objects that need it, and those that depend on them, from every model in the project's `models/` folder.

11. When `Exit` is clicked or the browser window is closed and there are unsaved changes, ask to confirm "Exit without saving changes" and stop the server if the answer is yes. A red dot next to the project name shows that there are unsaved changes.

12. The `Settings` page shows the global variables by module, one tab each, with an `arras` tab for the globals that every project has.

13. During the initial load of the web app, a starting message shows the copyright, the license, and the initialization progress for at least 3 seconds.

14. Clicking the `Arras Energy` brand in the upper left corner shows the same message, with a table of all the loaded modules and their copyright, version, and license information.

## Request (maintainer, 2026-12-03, #125)

15. Projects, model and data files, and modules can come from URLs: the `Project` tab has `Download…` (a project from an archive, a GitHub repository or folder, or a model), the files section has `Import URL…` next to `Upload…`, and the `Install module` dialog takes an optional URL to install the module from.

## Request (maintainer, 2026-12-14, #152)

16. The `Project` tab has an `Archive` button to the right of `Save as…`, which downloads a zip file archive of the current project. The `Open` dropdown has an `Archive…` item, which opens a zip file upload dialog; the uploaded archive is extracted into a new folder of the projects folder and the project opens.

## Request (maintainer, 2026-12-20, #161)

17. The list of globals on the `Settings` page can be long and is not ordered in any particular way, so a sort beside the heading for the global name orders it by name.

## Request (maintainer, 2026-12-20, #157)

18. A single nested `Run` dropdown on the top bar replaces the `Run PF` and `Run OPF` buttons; they are under `Run`, labeled `PF` and `OPF`. Under `Run`, a `QSTS` label has two run options below it: `Timeseries` runs the traditional GridLAB-D time-series solution from start time to stop time using dynamic time-stepping, and `Realtime` runs the time series starting now with 1-second time steps every second, so that the simulation clock stays locked to the wall clock.

The implementation is described in `DESIGN.md` decisions 16.14 to 16.22, 16.25 to 16.28, 16.33, and 16.35, and the page protocol between the Arras Energy page and the module editors in the `arras.editor` documentation.
