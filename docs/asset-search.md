# Find an asset

Use **Ctrl F** over the model or click the magnifier at the far left of the Painter shelf. Type **stitch**. You can see both brush tips and smart masks. Choose **Brushes** to narrow it to thread and seam brushes. Click one, or use **Up** and **Down**, then **Enter**. The model stays in view.

A small card icon identifies its type in the mixed list. The gold stars mark favorites. Click the header star to restrict this search to favorites. Drag a card onto the model, UVs, a layer or a texture set just as you would in the [ordinary shelf](workspace.md#drag-an-asset-from-the-shelf). Material cards use the current application mode from Materials.

## Keep a search

Click the bookmark and give your search a name. **Ctrl Enter** saves it directly under the query text. These shortcuts apply while the field has focus. Save the .blend to retain the search. You can keep 40 searches per scene. A name, the text, the selected type and the favorite filter are stored. Repeating the same combination updates its label.

Open the folder on the right or right-click the main magnifier to recall a search. **All favorites** shows starred assets across all five tabs. The × beside a saved name removes that search. No artwork is removed.

| While typing | Result |
| --- | --- |
| Tab or Shift Tab | Next or previous asset type |
| Up or Down | Previous or next card |
| Enter | Use the selected match |
| Shift Enter | Leave the results visible without applying |
| Ctrl Enter | Save the search |
| Ctrl A | Select the query for replacement |
| Home, End, Left, Right | Move within the text |
| Esc | Restore the previous search or return to the shelf |

After typing, click the × beside the search tools to restore the regular shelf. Filters on regular tabs stay as they were. If editing a path, leave the path controls first. The magnifier works even when workspace shortcuts are disabled.

## Search examples

| Try | Matches |
| --- | --- |
| `n:"Twin stitch"=` | A card with this exact name, ignoring case |
| `u:brush= n:lash,fur` | Brushes matching either name fragment |
| `n:stitch! -n:twin!` | A name containing stitch and excluding twin |
| `p:project/brushes/^` | Local and imported brushes |
| `s:starter= paw` | Starter cards matching paw |
| `u:smartmask= s:project=` | Imported and saved masks |
| `n:stitch&` | Names ending in stitch |
| `n:^tw.n.*ch$#` | Names matching a short character pattern |

Spaces separate requirements. Use a comma within one requirement for alternatives. Double quotes keep spaces together. A backslash escapes the following character. A leading hyphen excludes a match. Ordinary words can skip letters in order within a card name or an explicitly requested field. Tooltips and tags use contiguous matches. Use `!` for a contiguous fragment, `=` for equality, `^` for a prefix or `&` for a suffix.

- **n** searches the displayed name. **u** uses `brush`, `material`, `smartmaterial`, `smartmask`, `alpha` for a stencil and `image` for a decal.
- **s** selects `starter` or `project`. **p** searches a logical location such as `project/Brushes/Edge stitch`. These paths describe cards currently available in Blender. Searching never scans your disks.
- Unqualified words also match local tags, brush descriptors and tooltips. The typing field takes up to 192 characters. A `#` suffix enables a bounded pattern with individual characters, ranges, dot, anchors and the quantifiers `*`, `+`, `?`. Patterns have a 64-character limit and omit groups and backreferences. Use comma alternatives instead of a vertical bar.

The interaction draws on Adobe’s [asset navigation](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/assets/navigation), [advanced queries](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/assets/advanced-search-queries) and [saved searches](https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/interface/assets/saved-searches). The matching order and tags are local to this add-on. You can recall searches in the same shelf. External Painter libraries and sub-library tabs are outside this search.
