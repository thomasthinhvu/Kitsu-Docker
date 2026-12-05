KITSU DOCKER — Plugins Auto-Discovery Folder
==============================================

Drop any app folder (e.g. DavinciToAE, Nuke Graph, Kitsu-Feedback...)
or standalone launcher (.bat, .exe, .py, .sh, .command) into this folder.
KITSU DOCKER will automatically detect it and add a button on KITSU CORE!

Optional customization (place a `plugin.json` inside the app folder):
{
  "label": "NUKE GRAPH",
  "subtitle": "Node Graph Viewer",
  "entry": "NkView.bat",
  "accent_color": "#3B82F6",
  "icon": "icon.png",
  "drop_extensions": [".nk", ".nknc"]
}
