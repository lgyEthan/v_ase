; Installer pages and branding. File associations stay in the generated
; file-associations.nsh, which defines customInstall and customUnInstall.
!include "${BUILD_RESOURCES_DIR}\file-associations.nsh"

; Sharp on high-DPI displays. Without this, Windows stretches the whole
; installer window as a bitmap, which blurs text and artwork alike.
ManifestDPIAware true

; ---------------------------------------------------------------------------
; Artwork rendered for each display scale (scripts/build_installer_art.py).
; The variant that covers the image control is shown at its native size, so
; no bitmap is ever stretched.
!define VASE_ART "${BUILD_RESOURCES_DIR}\installer-art"

Var /GLOBAL vaseArtReady

!macro vaseArtFiles KIND
  File "/oname=$PLUGINSDIR\vase-${KIND}-100.bmp" "${VASE_ART}\${KIND}-100.bmp"
  File "/oname=$PLUGINSDIR\vase-${KIND}-125.bmp" "${VASE_ART}\${KIND}-125.bmp"
  File "/oname=$PLUGINSDIR\vase-${KIND}-150.bmp" "${VASE_ART}\${KIND}-150.bmp"
  File "/oname=$PLUGINSDIR\vase-${KIND}-175.bmp" "${VASE_ART}\${KIND}-175.bmp"
  File "/oname=$PLUGINSDIR\vase-${KIND}-200.bmp" "${VASE_ART}\${KIND}-200.bmp"
  File "/oname=$PLUGINSDIR\vase-${KIND}-225.bmp" "${VASE_ART}\${KIND}-225.bmp"
  File "/oname=$PLUGINSDIR\vase-${KIND}-250.bmp" "${VASE_ART}\${KIND}-250.bmp"
  File "/oname=$PLUGINSDIR\vase-${KIND}-300.bmp" "${VASE_ART}\${KIND}-300.bmp"
!macroend

; Only one of the installer or the uninstaller is compiled at a time, so the
; plain variables above are never shared between the two.
!macro vaseArtFunctions UN
  Function ${UN}vaseExtractArt
    StrCmp $vaseArtReady "1" vaseArtExtracted
    InitPluginsDir
    !insertmacro vaseArtFiles sidebar
    !insertmacro vaseArtFiles header
    StrCpy $vaseArtReady "1"
    vaseArtExtracted:
  FunctionEnd

  ; In: $R0 image control, $R1 kind (sidebar|header), $R2 base width, $R3 base height.
  ; Loads the smallest rendered scale that covers the control and fits it to
  ; the control with GDI halftone reduction (a few percent at most), so the
  ; artwork is never enlarged.
  Function ${UN}vaseApplyArt
    Push $0
    Push $1
    Push $2
    Push $3
    Push $4
    Push $5
    Push $6
    Push $7
    Push $8
    Push $9
    IntCmp $R0 0 vaseArtDone
    Call ${UN}vaseExtractArt
    System::Call "*(i,i,i,i)p.r0"
    System::Call "user32::GetClientRect(p R0, p r0)"
    System::Call "*$0(i,i,i.r1,i.r2)"
    System::Free $0
    IntCmp $1 0 vaseArtDone vaseArtDone
    IntCmp $2 0 vaseArtDone vaseArtDone
    ; Scale needed in each direction, in percent, rounded up; keep the larger.
    IntOp $3 $1 * 100
    IntOp $3 $3 + $R2
    IntOp $3 $3 - 1
    IntOp $3 $3 / $R2
    IntOp $4 $2 * 100
    IntOp $4 $4 + $R3
    IntOp $4 $4 - 1
    IntOp $4 $4 / $R3
    IntCmp $3 $4 +2 0 +2
    StrCpy $3 $4
    StrCpy $5 300
    IntCmp $3 250 0 0 +2
    StrCpy $5 250
    IntCmp $3 225 0 0 +2
    StrCpy $5 225
    IntCmp $3 200 0 0 +2
    StrCpy $5 200
    IntCmp $3 175 0 0 +2
    StrCpy $5 175
    IntCmp $3 150 0 0 +2
    StrCpy $5 150
    IntCmp $3 125 0 0 +2
    StrCpy $5 125
    IntCmp $3 100 0 0 +2
    StrCpy $5 100
    ; LR_LOADFROMFILE | LR_CREATEDIBSECTION at the file's own size.
    System::Call "user32::LoadImageW(p 0, w '$PLUGINSDIR\vase-$R1-$5.bmp', i 0, i 0, i 0, i 0x2010)p.r6"
    IntCmp $6 0 vaseArtDone
    System::Alloc 32
    Pop $0
    System::Call "gdi32::GetObjectW(p r6, i 32, p r0)"
    System::Call "*$0(i,i.r3,i.r4)"
    System::Free $0
    System::Call "user32::GetDC(p 0)p.r7"
    System::Call "gdi32::CreateCompatibleDC(p r7)p.r8"
    System::Call "gdi32::CreateCompatibleDC(p r7)p.r9"
    System::Call "gdi32::CreateCompatibleBitmap(p r7, i r1, i r2)p.r0"
    System::Call "gdi32::SelectObject(p r8, p r6)"
    System::Call "gdi32::SelectObject(p r9, p r0)"
    System::Call "gdi32::SetStretchBltMode(p r9, i 4)"
    System::Call "gdi32::SetBrushOrgEx(p r9, i 0, i 0, p 0)"
    System::Call "gdi32::StretchBlt(p r9, i 0, i 0, i r1, i r2, p r8, i 0, i 0, i r3, i r4, i 0x00CC0020)"
    System::Call "gdi32::DeleteDC(p r8)"
    System::Call "gdi32::DeleteDC(p r9)"
    System::Call "user32::ReleaseDC(p 0, p r7)"
    System::Call "gdi32::DeleteObject(p r6)"
    ; STM_SETIMAGE, IMAGE_BITMAP. The page frees its own original image.
    SendMessage $R0 0x0172 0 $0
    vaseArtDone:
    Pop $9
    Pop $8
    Pop $7
    Pop $6
    Pop $5
    Pop $4
    Pop $3
    Pop $2
    Pop $1
    Pop $0
  FunctionEnd

  ; Welcome and finish pages: the image is the page's first control.
  Function ${UN}vaseSidebarArt
    Push $R0
    Push $R1
    Push $R2
    Push $R3
    FindWindow $R0 "#32770" "" $HWNDPARENT
    System::Call "user32::GetWindow(p R0, i 5)p.R0"
    StrCpy $R1 sidebar
    StrCpy $R2 164
    StrCpy $R3 314
    Call ${UN}vaseApplyArt
    Pop $R3
    Pop $R2
    Pop $R1
    Pop $R0
  FunctionEnd

  Function ${UN}vaseGuiInit
    Push $R0
    Push $R1
    Push $R2
    Push $R3
    GetDlgItem $R0 $HWNDPARENT 1046
    StrCpy $R1 header
    StrCpy $R2 150
    StrCpy $R3 57
    Call ${UN}vaseApplyArt
    Pop $R3
    Pop $R2
    Pop $R1
    Pop $R0
  FunctionEnd
!macroend

!ifdef BUILD_UNINSTALLER
  !insertmacro vaseArtFunctions "un."
!else
  !insertmacro vaseArtFunctions ""
!endif
; ---------------------------------------------------------------------------
; One progress bar that only moves forward. The stock bar is driven by NSIS
; instruction counts and by the 7-Zip plugin, and jumps back and forth; it is
; hidden, and this bar shows the real stages instead (see
; scripts/patch_nsis_progress.cjs for the extraction hooks).
!ifndef BUILD_UNINSTALLER
  Var /GLOBAL vaseBar
  Var /GLOBAL vaseCallback
  Var /GLOBAL vaseDone
  Var /GLOBAL vaseTotal
  Var /GLOBAL vasePercent
  Var /GLOBAL vaseSwap
  ; Install stage, see vaseOnUserAbort below.
  Var /GLOBAL vaseStage

  !define VASE_PBM_SETPOS 0x0402
  !define VASE_PBM_SETRANGE32 0x0406

  ; The status line above the bar. Details still go to the (hidden) list, but
  ; NSIS no longer overwrites the status with every instruction it runs.
  !macro vaseStatus TEXT
    SetDetailsPrint textonly
    DetailPrint "${TEXT}"
    SetDetailsPrint listonly
  !macroend

  ; Position in thousandths, plus the status line.
  !macro vaseInstallProgress POS TEXT
    SendMessage $vaseBar ${VASE_PBM_SETPOS} ${POS} 0
    !insertmacro vaseStatus "${TEXT}"
  !macroend

  Function vaseInstFilesShow
    ; Installing: closing is ignored until vasePrepareFiles enables Cancel.
    StrCpy $vaseStage 0
    Push $0
    Push $1
    Push $2
    Push $3
    Push $4
    Push $5
    Push $6
    FindWindow $5 "#32770" "" $HWNDPARENT
    GetDlgItem $0 $5 1004
    IntCmp $0 0 vaseKeepStock
    System::Call "*(i,i,i,i)p.r1"
    System::Call "user32::GetWindowRect(p r0, p r1)"
    System::Call "user32::MapWindowPoints(p 0, p r5, p r1, i 2)"
    System::Call "*$1(i.r2,i.r3,i.r4,i.r6)"
    System::Free $1
    IntOp $4 $4 - $2
    IntOp $6 $6 - $3
    ; WS_CHILD | WS_VISIBLE | PBS_SMOOTH
    System::Call "user32::CreateWindowExW(i 0, w 'msctls_progress32', w '', i 0x50000001, i r2, i r3, i r4, i r6, p r5, p 0, p 0, p 0)p.r1"
    StrCpy $vaseBar $1
    IntCmp $vaseBar 0 vaseKeepStock
    ShowWindow $0 0
    SendMessage $vaseBar ${VASE_PBM_SETRANGE32} 0 1000
    SendMessage $vaseBar ${VASE_PBM_SETPOS} 15 0
    vaseKeepStock:
    Pop $6
    Pop $5
    Pop $4
    Pop $3
    Pop $2
    Pop $1
    Pop $0
  FunctionEnd

  ; Nsis7z reports bytes done and the total; extraction fills 3% to 82%.
  ; Sizes can exceed 2 GB, so the arithmetic is 64-bit.
  Function vaseExtractProgress
    Pop $vaseDone
    Pop $vaseTotal
    System::Int64Op $vaseDone > $vaseTotal
    Pop $vaseSwap
    StrCmp $vaseSwap 1 0 vaseOrdered
    StrCpy $vaseSwap $vaseDone
    StrCpy $vaseDone $vaseTotal
    StrCpy $vaseTotal $vaseSwap
    vaseOrdered:
    StrCmp $vaseTotal 0 vaseNoTotal
    System::Int64Op $vaseDone * 790
    Pop $vaseDone
    System::Int64Op $vaseDone / $vaseTotal
    Pop $vaseDone
    IntOp $vaseDone $vaseDone + 30
    SendMessage $vaseBar ${VASE_PBM_SETPOS} $vaseDone 0
    IntOp $vaseDone $vaseDone / 10
    StrCmp $vaseDone $vasePercent vaseNoTotal
    StrCpy $vasePercent $vaseDone
    !insertmacro vaseStatus "Installing files... $vasePercent%"
    vaseNoTotal:
  FunctionEnd

  ; -------------------------------------------------------------------------
  ; Cancel at any time before the files are put in place.
  ;
  ; electron-builder removes the previous version first and then unpacks the
  ; new one with a plugin that cannot be stopped, so its Cancel button stays
  ; disabled. Here (see scripts/patch_nsis_progress.cjs) the app is unpacked
  ; into the installer's temporary folder first, by 7-Zip in a child process
  ; that can be stopped at any moment, with Cancel enabled throughout.
  ; Cancelling stops 7-Zip, deletes everything unpacked so far and exits;
  ; the previous version, if any, is untouched. Only then is Cancel turned
  ; off, the previous version removed and the unpacked folders moved into
  ; place, which on the same drive takes a moment.
  ;
  ; Stages ($vaseStage): empty on the pages before and after, 0 from the
  ; progress page until Cancel is enabled, 1 while Cancel works, 2 once files
  ; are being put in place, 3 while cancelling.
  Var /GLOBAL vaseCancel
  Var /GLOBAL vaseCancelButton
  Var /GLOBAL vaseStaged
  Var /GLOBAL vaseMoved
  Var /GLOBAL vaseArchive
  Var /GLOBAL vaseLog
  Var /GLOBAL vaseProcess
  Var /GLOBAL vaseShown

  ; Staging needs the single x64 7-Zip package the desktop build makes.
  !ifdef APP_64
  !ifndef APP_32
  !ifndef APP_ARM64
  !ifndef ZIP_COMPRESSION
  !ifndef APP_PACKAGE_URL
  !ifndef APP_BUILD_DIR
  !ifndef ONE_CLICK
    !define VASE_STAGED_PACKAGE
  !endif
  !endif
  !endif
  !endif
  !endif
  !endif
  !endif

  ; 7-Zip's console program, copied by scripts/after_pack.cjs from the copy
  ; electron-builder itself uses. Without it, unpacking falls back to the
  ; plugin, and Cancel then waits for the unpacking to finish.
  !define VASE_7ZA "${PROJECT_DIR}\.cache\nsis-7za\7za.exe"
  !if /FileExists "${VASE_7ZA}"
    !define VASE_7ZA_AVAILABLE
  !endif

  ; Called by NSIS on the window's own thread whenever Cancel, Esc or the
  ; close box is used. The install runs on another thread at the same time,
  ; so this only touches its own variables: never $0-$9, $R0-$R9 or the stack.
  Function vaseOnUserAbort
    StrCmp $vaseStage "" vaseAbortClose
    StrCmp $vaseCancel 1 vaseAbortStay
    StrCmp $vaseStage 1 0 vaseAbortStay
    MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Stop installing v_ase?$\r$\n$\r$\nThe temporary installation files will be removed. An existing installation will be kept." IDNO vaseAbortStay
    ; Request first, then look. The install checks the request again after it
    ; leaves stage 1, so a request made at that moment is never lost: either
    ; it cancels, or vaseAfterCopy says that it came too late.
    StrCpy $vaseCancel 1
    StrCmp $vaseStage 1 0 vaseAbortStay
    EnableWindow $vaseCancelButton 0
    SendMessage $vaseCancelButton 0x000C 0 "STR:Cancelling..."
    vaseAbortStay:
    Abort
    vaseAbortClose:
  FunctionEnd

  ; After installing, the window closes normally again (finish page).
  Function vaseInstFilesLeave
    StrCpy $vaseStage ""
  FunctionEnd

  Function vaseStopExtractor
    StrCmp $vaseProcess "" vaseStopDone
    System::Call "kernel32::TerminateProcess(p $vaseProcess, i 1)"
    System::Call "kernel32::WaitForSingleObject(p $vaseProcess, i 15000)"
    System::Call "kernel32::CloseHandle(p $vaseProcess)"
    StrCpy $vaseProcess ""
    vaseStopDone:
  FunctionEnd

  ; Deletes a folder of unpacked files. The command processor removes
  ; thousands of files several times faster than RMDir; RMDir then removes
  ; whatever is left, if anything.
  !macro vaseRemoveFolder DIR
    nsExec::Exec '"$SYSDIR\cmd.exe" /d /c rd /s /q "${DIR}"'
    Pop $vaseSwap
    RMDir /r "${DIR}"
  !macroend

  ; Never returns: removes what this run unpacked and exits.
  Function vaseCancelInstall
    StrCpy $vaseStage 3
    !insertmacro vaseStatus "Cancelling..."
    ; Leave the folders being removed, so none is held open.
    SetOutPath $TEMP
    Call vaseStopExtractor
    !insertmacro vaseStatus "Cancelling: removing the files unpacked so far..."
    !insertmacro vaseRemoveFolder "$PLUGINSDIR\7z-out"
    Delete "$vaseArchive"
    Delete "$vaseLog"
    Delete "$PLUGINSDIR\vase-7za.exe"
    ; A fresh install's folder is still empty; a previous version is kept.
    RMDir "$INSTDIR"
    MessageBox MB_OK|MB_ICONINFORMATION "Installation was cancelled. An existing installation was kept." /SD IDOK
    ; ERROR_CANCELLED
    SetErrorLevel 1223
    Quit
  FunctionEnd

  !macro vaseCancelPoint
    StrCmp $vaseCancel 1 0 +2
    Call vaseCancelInstall
  !macroend

  !ifdef VASE_7ZA_AVAILABLE
  ; 7-Zip writes "\r 42% 1234 - name" to its log: the last number before a
  ; percent sign near the end is the progress. Extraction fills 3% to 82%.
  Function vaseExtractPercent
    Push $1
    Push $2
    Push $3
    Push $4
    Push $5
    ClearErrors
    FileOpen $1 "$vaseLog" r
    IfErrors vasePercentDone
    FileSeek $1 0 END $2
    IntCmp $2 96 vasePercentHead vasePercentHead
    FileSeek $1 -96 END
    Goto vasePercentScan
    vasePercentHead:
    FileSeek $1 0 SET
    vasePercentScan:
    StrCpy $3 ""
    StrCpy $4 ""
    vasePercentByte:
      ClearErrors
      FileReadByte $1 $5
      IfErrors vasePercentRead
      IntCmp $5 37 vasePercentSign
      IntCmp $5 48 0 vasePercentOther
      IntCmp $5 57 0 0 vasePercentOther
      IntOp $5 $5 - 48
      StrCpy $3 "$3$5"
      StrCpy $3 $3 "" -3
      Goto vasePercentByte
      vasePercentSign:
      StrCmp $3 "" vasePercentOther
      StrCpy $4 $3
      vasePercentOther:
      StrCpy $3 ""
      Goto vasePercentByte
    vasePercentRead:
    FileClose $1
    StrCmp $4 "" vasePercentDone
    IntCmp $4 100 +2 +2
    StrCpy $4 100
    IntCmp $4 $vaseShown vasePercentDone vasePercentDone
    StrCpy $vaseShown $4
    IntOp $4 $4 * 790
    IntOp $4 $4 / 100
    IntOp $4 $4 + 30
    SendMessage $vaseBar ${VASE_PBM_SETPOS} $4 0
    !insertmacro vaseStatus "Installing files... $vaseShown%"
    vasePercentDone:
    Pop $5
    Pop $4
    Pop $3
    Pop $2
    Pop $1
  FunctionEnd
  !endif

  ; Unpacks $vaseArchive into $PLUGINSDIR\7z-out with 7-Zip's program,
  ; checking for Cancel every fifth of a second, and sets $vaseStaged. If the
  ; helper is bundled but cannot start, vasePrepareFiles aborts the update.
  ; Builds without the helper use the section's extraction plugin.
  Function vaseExtractStaged
    Push $0
    Push $1
    Push $2
    Push $3
    Push $4
    Push $5
    Push $6
    Push $7
    SetOutPath $PLUGINSDIR
    RMDir /r "$PLUGINSDIR\7z-out"
    CreateDirectory "$PLUGINSDIR\7z-out"
    StrCpy $vaseShown -1
    !insertmacro vaseInstallProgress 30 "Installing files..."
    !ifdef VASE_7ZA_AVAILABLE
      File "/oname=$PLUGINSDIR\vase-7za.exe" "${VASE_7ZA}"
      ; 7-Zip's output goes to a log both sides can open at once.
      StrCpy $3 "$vaseLog"
      System::Call "*(&l4, p 0, i 1)p.r1"
      System::Call "kernel32::CreateFileW(w r3, i 0x40000000, i 3, p r1, i 2, i 0x80, p 0)p.r2"
      System::Free $1
      StrCmp $2 0 vaseExtractEnd
      StrCmp $2 -1 vaseExtractEnd
      ; STARTF_USESHOWWINDOW | STARTF_USESTDHANDLES, hidden, no console.
      System::Call "*(&l4, p 0, p 0, p 0, i 0, i 0, i 0, i 0, i 0, i 0, i 0, i 0x101, &i2 0, &i2 0, p 0, p 0, p r2, p r2)p.r3"
      System::Call "*(p 0, p 0, i 0, i 0)p.r4"
      StrCpy $5 '"$PLUGINSDIR\vase-7za.exe" x -y -bb0 -bso0 -bse2 -bsp1 "-o$PLUGINSDIR\7z-out" "$vaseArchive"'
      System::Call "kernel32::CreateProcessW(p 0, w r5, p 0, p 0, i 1, i 0x08000000, p 0, p 0, p r3, p r4)i.r6"
      System::Call "*$4(p .r7, p .r0)"
      System::Free $3
      System::Free $4
      System::Call "kernel32::CloseHandle(p r2)"
      StrCmp $6 0 vaseExtractEnd
      System::Call "kernel32::CloseHandle(p r0)"
      StrCpy $vaseProcess $7
      vaseExtractWait:
        System::Call "kernel32::WaitForSingleObject(p $vaseProcess, i 200)i.r0"
        !insertmacro vaseCancelPoint
        Call vaseExtractPercent
        ; WAIT_TIMEOUT
        IntCmp $0 258 vaseExtractWait
      System::Call "kernel32::GetExitCodeProcess(p $vaseProcess, *i .r0)"
      System::Call "kernel32::CloseHandle(p $vaseProcess)"
      StrCpy $vaseProcess ""
      Delete "$vaseLog"
      Delete "$PLUGINSDIR\vase-7za.exe"
      StrCmp $0 0 0 vaseExtractFailed
      StrCpy $vaseStaged 1
      Goto vaseExtractEnd
      vaseExtractFailed:
      ; Disk full, damaged download: stop before anything is removed.
      SetOutPath $TEMP
      !insertmacro vaseRemoveFolder "$PLUGINSDIR\7z-out"
      Delete "$vaseArchive"
      RMDir "$INSTDIR"
      MessageBox MB_OK|MB_ICONSTOP "v_ase could not unpack its files (7-Zip error $0).$\r$\n$\r$\nCheck the available disk space and try again. An existing installation was kept." /SD IDOK
      SetErrorLevel 2
      Quit
      vaseExtractEnd:
    !endif
    Pop $7
    Pop $6
    Pop $5
    Pop $4
    Pop $3
    Pop $2
    Pop $1
    Pop $0
  FunctionEnd

  ; Inserted in electron-builder's install section before the previous
  ; version is removed.
  !ifdef VASE_STAGED_PACKAGE
    !macro vasePrepareFiles
      StrCpy $vaseCancel 0
      StrCpy $vaseStaged 0
      StrCpy $vaseProcess ""
      StrCpy $vaseArchive "$PLUGINSDIR\app-64.${COMPRESSION_METHOD}"
      StrCpy $vaseLog "$PLUGINSDIR\vase-7za.log"
      GetDlgItem $vaseCancelButton $HWNDPARENT 2
      StrCpy $vaseStage 1
      EnableWindow $vaseCancelButton 1
      !insertmacro vaseInstallProgress 15 "Preparing files..."
      ; The packed app is stored as it is, like the template does.
      !ifdef COMPRESS
        SetCompress off
      !endif
      File "/oname=$vaseArchive" "${APP_64}"
      !ifdef COMPRESS
        SetCompress "${COMPRESS}"
      !endif
      !insertmacro vaseCancelPoint
      Call vaseExtractStaged
      StrCmp $vaseStaged 1 vasePrepareUnpacked
      !ifdef VASE_7ZA_AVAILABLE
        ; If Windows blocks the extractor, leave the old installation in place.
        MessageBox MB_OK|MB_ICONSTOP "The installer could not start its file extractor. Check your application permissions and try again." /SD IDOK
        SetErrorLevel 2
        Quit
      !else
      ; The plugin cannot be interrupted; Cancel takes effect when it ends.
      SetOutPath "$PLUGINSDIR\7z-out"
      GetFunctionAddress $vaseCallback vaseExtractProgress
      ClearErrors
      Nsis7z::ExtractWithCallback "$vaseArchive" $vaseCallback
      IfErrors vasePrepareInvalid
      SetOutPath $PLUGINSDIR
      StrCpy $vaseStaged 1
      !endif
      vasePrepareUnpacked:
      IfFileExists "$PLUGINSDIR\7z-out\${APP_EXECUTABLE_FILENAME}" 0 vasePrepareInvalid
      IfFileExists "$PLUGINSDIR\7z-out\resources\app.asar" 0 vasePrepareInvalid
      Goto vasePrepareReady
      vasePrepareInvalid:
      MessageBox MB_OK|MB_ICONSTOP "The application files could not be unpacked. Check the available disk space and try again." /SD IDOK
      SetErrorLevel 2
      Quit
      vasePrepareReady:
      !insertmacro vaseCancelPoint
      ; The last point where Cancel works. Leave stage 1 first, then look at
      ; the request once more (see vaseOnUserAbort).
      StrCpy $vaseStage 2
      EnableWindow $vaseCancelButton 0
      !insertmacro vaseCancelPoint
      !insertmacro vaseInstallProgress 820 "Finishing installation..."
    !macroend
  !endif

  ; Moves the unpacked folders into place: on the same drive a rename, not a
  ; copy. Whatever cannot be moved (another drive, a file in the way) is left
  ; for the template's copy, which overwrites as before.
  Function vaseMoveStaged
    Push $0
    Push $1
    StrCpy $vaseMoved 0
    !insertmacro vaseInstallProgress 860 "Putting files in place and setting their permissions..."
    FindFirst $0 $1 "$PLUGINSDIR\7z-out\*"
    vaseMoveNext:
      StrCmp $1 "" vaseMoveListed
      StrCmp $1 "." vaseMoveSkip
      StrCmp $1 ".." vaseMoveSkip
      ClearErrors
      Rename "$PLUGINSDIR\7z-out\$1" "$OUTDIR\$1"
      ; Plain instructions: LogicLib is not loaded yet where this file is included.
      IfErrors vaseMoveSkip
      ; A move keeps the permissions of the installer's temporary folder.
      ; In an install for all users, which runs elevated, only
      ; Administrators can open those files, so v_ase would not start for
      ; anyone. Give the moved item the install folder's inherited
      ; permissions all the way down: resetting the top item alone leaves
      ; the files inside it locked. Only what was just moved is touched.
      nsExec::Exec '"$SYSDIR\icacls.exe" "$OUTDIR\$1" /reset /T /C /Q'
      Pop $vaseSwap
      StrCmp $vaseSwap 0 vaseMoveSkip
      DetailPrint "icacls could not reset every permission under $1 ($vaseSwap)"
      vaseMoveSkip:
      FindNext $0 $1
      Goto vaseMoveNext
    vaseMoveListed:
    FindClose $0
    StrCpy $vaseMoved 1
    FindFirst $0 $1 "$PLUGINSDIR\7z-out\*"
    vaseMoveCheck:
      StrCmp $1 "" vaseMoveChecked
      StrCmp $1 "." vaseMoveCheckNext
      StrCmp $1 ".." vaseMoveCheckNext
      StrCpy $vaseMoved 0
      Goto vaseMoveChecked
      vaseMoveCheckNext:
      FindNext $0 $1
      Goto vaseMoveCheck
    vaseMoveChecked:
    FindClose $0
    Pop $1
    Pop $0
  FunctionEnd

  ; Template hook: unpack here only when nothing was staged.
  !macro vaseExtractArchive FILE
    StrCmp $vaseStaged 1 vaseArchiveStaged
    !insertmacro vaseInstallProgress 30 "Installing files..."
    GetFunctionAddress $vaseCallback vaseExtractProgress
    Nsis7z::ExtractWithCallback "${FILE}" $vaseCallback
    vaseArchiveStaged:
  !macroend

  ; Template hook before its copy, which reports no progress of its own.
  ; Staged files are moved instead; the copy then only handles what is left.
  !macro vaseBeforeCopy
    StrCmp $vaseStaged 1 0 vaseCopyAsBefore
    Call vaseMoveStaged
    ClearErrors
    StrCmp $vaseMoved 1 DoneExtract7za
    vaseCopyAsBefore:
    !insertmacro vaseInstallProgress 880 "Copying files..."
    ClearErrors
  !macroend

  !macro vaseAfterCopy
    !insertmacro vaseInstallProgress 900 "Creating shortcuts..."
    StrCmp $vaseCancel 1 0 +2
    MessageBox MB_OK|MB_ICONINFORMATION "Cancel came as the new files were being put in place, so the installation is being completed. v_ase can be removed in Settings > Apps." /SD IDOK
  !macroend
!endif

!macro customHeader
  BrandingText "v_ase ${VERSION} - AGPL-3.0-or-later"
!macroend

!macro customWelcomePage
  ; The first page: the header artwork is replaced once the window exists.
  !define MUI_CUSTOMFUNCTION_GUIINIT vaseGuiInit
  ; Must be set before the first page: Cancel while installing.
  !define MUI_CUSTOMFUNCTION_ABORT vaseOnUserAbort
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW vaseSidebarArt
  !define MUI_WELCOMEPAGE_TITLE "Welcome to v_ase ${VERSION}"
  !define MUI_WELCOMEPAGE_TEXT "v_ase views, edits and renders atomic structures, trajectories and volumetric data, with the same interface as the Python package.$\r$\n$\r$\nThis installer includes its own Python runtime, so existing Python or Conda environments are not changed.$\r$\n$\r$\nA short guided tour is offered the first time v_ase starts. It opens in its own window and never touches your documents.$\r$\n$\r$\nClick Next to continue."
  !insertmacro MUI_PAGE_WELCOME
!macroend

!macro customPageAfterChangeDir
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW vaseInstFilesShow
  !define MUI_PAGE_CUSTOMFUNCTION_LEAVE vaseInstFilesLeave
!macroend

; The same finish page as electron-builder's, with sharp artwork.
!macro customFinishPage
  !ifndef HIDE_RUN_AFTER_FINISH
    Function StartApp
      ${if} ${isUpdated}
        StrCpy $1 "--updated"
      ${else}
        StrCpy $1 ""
      ${endif}
      ${StdUtils.ExecShellAsUser} $0 "$launchLink" "open" "$1"
    FunctionEnd

    !define MUI_FINISHPAGE_RUN
    !define MUI_FINISHPAGE_RUN_TEXT "Launch v_ase"
    !define MUI_FINISHPAGE_RUN_FUNCTION "StartApp"
  !endif
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW vaseSidebarArt
  !insertmacro MUI_PAGE_FINISH
!macroend

!macro customUnWelcomePage
  !define MUI_CUSTOMFUNCTION_UNGUIINIT un.vaseGuiInit
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW un.vaseSidebarArt
  !insertmacro MUI_UNPAGE_WELCOME
  ; Defined here: they need MUI2 and the install mode, included after this file.
  !insertmacro vaseDataPageFunctions
  UninstPage custom un.vaseDataPage un.vaseDataPageLeave
!macroend

; ---------------------------------------------------------------------------
; Settings and downloaded data. Electron and the Python backend keep them in
; %APPDATA%\v_ase: preferences, tutorial progress, caches, the backend log
; and any renderer downloaded from the app (Cycles). They are kept unless the
; person ticks the box on this page, so a later install starts where they
; left off. An update runs the uninstaller silently with --updated and never
; shows the page; vaseChooseAppData checks that again before anything goes.
; Silent uninstalls keep electron-builder's own --delete-app-data switch.
!ifdef BUILD_UNINSTALLER
  !include nsDialogs.nsh
  Var /GLOBAL vaseRemoveData
  Var /GLOBAL vaseDataBox

  !macro vaseDataPageFunctions
  Function un.vaseDataPage
    ${if} ${isUpdated}
      Abort
    ${endif}
    SetShellVarContext current
    StrCpy $R9 "$APPDATA\${PRODUCT_FILENAME}"
    ${if} $installMode == "all"
      SetShellVarContext all
    ${endif}
    ; Nothing kept: nothing to ask.
    ${ifNot} ${FileExists} "$R9\*.*"
      Abort
    ${endif}
    ${GetSize} "$R9" "/S=0M" $R8 $R7 $R6
    ${if} $R8 == "0"
      StrCpy $R8 "less than 1"
    ${endif}
    !insertmacro MUI_HEADER_TEXT "Settings and data" "Choose whether to keep your v_ase settings."
    nsDialogs::Create 1018
    Pop $R5
    ${if} $R5 == error
      Abort
    ${endif}
    ${NSD_CreateLabel} 0 0 100% 44u "v_ase keeps your settings, tutorial progress, caches and any renderer you downloaded from the app (such as Cycles) in:$\r$\n$R9$\r$\n$\r$\nThey are kept by default, so installing v_ase again picks up where you left off."
    Pop $R5
    ${NSD_CreateCheckbox} 0 52u 100% 12u "&Also delete my settings and downloaded data ($R8 MB)"
    Pop $vaseDataBox
    ${if} $vaseRemoveData == "1"
      ${NSD_Check} $vaseDataBox
    ${endif}
    ; Back does not run the leave function, so each click is recorded.
    ${NSD_OnClick} $vaseDataBox un.vaseDataBoxClick
    ${NSD_CreateLabel} 0 70u 100% 24u "Keep projects outside the install folder. If you select the box above, files in the settings folder are also permanently deleted."
    Pop $R5
    nsDialogs::Show
  FunctionEnd

  Function un.vaseDataBoxClick
    ; nsDialogs passes the box on the stack.
    Pop $R5
    Call un.vaseDataPageLeave
  FunctionEnd

  Function un.vaseDataPageLeave
    ${if} $vaseDataBox != ""
      ${NSD_GetState} $vaseDataBox $R5
      ${if} $R5 == ${BST_CHECKED}
        StrCpy $vaseRemoveData "1"
      ${else}
        StrCpy $vaseRemoveData "0"
      ${endif}
    ${endif}
  FunctionEnd
  !macroend

  ; Expanded in the uninstall section, after the program files and shortcuts
  ; are gone and just before electron-builder's own app data removal, which
  ; it switches on (scripts/patch_nsis_progress.cjs adds the hook).
  !macro vaseChooseAppData
    ${if} $vaseRemoveData == "1"
    ${andIfNot} ${isUpdated}
      DetailPrint "Removing settings and downloaded data..."
      StrCpy $isDeleteAppData "1"
    ${endif}
  !macroend
!endif

; Inserted just before the uninstaller's finish page.
!macro customUninstallPage
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW un.vaseSidebarArt
!macroend
