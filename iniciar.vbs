' Inicia a árvore Guimepa sem console e desvinculada desta sessão.
' Pode fechar o console/terminal logo depois de dar duplo clique aqui.
Set ws = CreateObject("WScript.Shell")
ws.CurrentDirectory = "C:\Users\DELL\Downloads\arvore_natal_guimepa"
ws.Run """C:\Users\DELL\AppData\Local\Programs\Python\Python313\pythonw.exe"" ""C:\Users\DELL\Downloads\arvore_natal_guimepa\arvore_natal_guimepa.py""", 0, False
