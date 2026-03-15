import os
import shutil
import threading
import time
from tkinter import *
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageTk
import imagehash
from datetime import datetime

class DuplicateImageFinder:
    def __init__(self, root):
        self.root = root
        self.root.title("Kép duplikátum kereső")
        self.root.geometry("1200x700")
        
        self.selected_folder = StringVar()
        self.duplicates = []  # [(hash, [(path, size, modified, keep?)])]
        self.current_index = 0
        self.search_active = False
        self.search_thread = None
        self.image_cache = {}  # Képek előnézetének cache-elése
        self.total_files = 0
        self.processed_files = 0
        
        self.setup_ui()
        
    def setup_ui(self):
        # Felső rész - mappa kiválasztás és info
        top_frame = Frame(self.root)
        top_frame.pack(pady=10, padx=10, fill=X)
        
        # Mappa kiválasztás
        folder_frame = Frame(top_frame)
        folder_frame.pack(fill=X)
        
        Label(folder_frame, text="Kiválasztott mappa:").pack(side=LEFT)
        Entry(folder_frame, textvariable=self.selected_folder, width=60).pack(side=LEFT, padx=5)
        Button(folder_frame, text="Tallózás", command=self.select_folder).pack(side=LEFT)
        
        # Keresés vezérlés
        control_frame = Frame(top_frame)
        control_frame.pack(fill=X, pady=5)
        
        self.search_btn = Button(control_frame, text="Keresés indítása", 
                                 command=self.start_search, width=15)
        self.search_btn.pack(side=LEFT, padx=5)
        
        self.stop_btn = Button(control_frame, text="Keresés leállítása", 
                               command=self.stop_search, state=DISABLED, width=15)
        self.stop_btn.pack(side=LEFT, padx=5)
        
        self.stats_label = Label(control_frame, text="Fájlok: 0 | Feldolgozva: 0 | Duplikátum: 0", 
                                 font=('Arial', 10, 'bold'))
        self.stats_label.pack(side=RIGHT, padx=10)
        
        # Progress bar - külön sorban
        progress_frame = Frame(top_frame)
        progress_frame.pack(fill=X, pady=5)
        
        Label(progress_frame, text="Feldolgozás:").pack(side=LEFT)
        self.progress = ttk.Progressbar(progress_frame, mode='determinate', length=600)
        self.progress.pack(side=LEFT, padx=10, fill=X, expand=True)
        
        self.progress_label = Label(progress_frame, text="0%", width=6)
        self.progress_label.pack(side=LEFT)
        
        # Középső rész - duplikátumok megjelenítése
        main_frame = Frame(self.root)
        main_frame.pack(fill=BOTH, expand=True, padx=10, pady=10)
        
        # Bal oldali kép
        left_frame = Frame(main_frame)
        left_frame.pack(side=LEFT, fill=BOTH, expand=True, padx=5)
        
        Label(left_frame, text="1. kép", font=('Arial', 12, 'bold')).pack()
        
        self.left_canvas = Canvas(left_frame, bg='lightgray', width=400, height=300)
        self.left_canvas.pack(pady=5)
        
        self.left_info = Text(left_frame, height=6, width=40, font=('Courier', 9))
        self.left_info.pack(fill=X, pady=5)
        
        Button(left_frame, text="Ezt tartsuk meg", 
               command=lambda: self.keep_current('left'), 
               font=('Arial', 10, 'bold')).pack(pady=5)
        
        # Jobb oldali kép
        right_frame = Frame(main_frame)
        right_frame.pack(side=RIGHT, fill=BOTH, expand=True, padx=5)
        
        Label(right_frame, text="2. kép", font=('Arial', 12, 'bold')).pack()
        
        self.right_canvas = Canvas(right_frame, bg='lightgray', width=400, height=300)
        self.right_canvas.pack(pady=5)
        
        self.right_info = Text(right_frame, height=6, width=40, font=('Courier', 9))
        self.right_info.pack(fill=X, pady=5)
        
        Button(right_frame, text="Ezt tartsuk meg", 
               command=lambda: self.keep_current('right'),
               font=('Arial', 10, 'bold')).pack(pady=5)
        
        # Alsó rész - navigáció
        bottom_frame = Frame(self.root)
        bottom_frame.pack(fill=X, padx=10, pady=10)
        
        nav_frame = Frame(bottom_frame)
        nav_frame.pack()
        
        Button(nav_frame, text="<< Előző", command=self.prev_duplicate, width=15).pack(side=LEFT, padx=5)
        
        self.counter_label = Label(nav_frame, text="0/0", font=('Arial', 12, 'bold'))
        self.counter_label.pack(side=LEFT, padx=20)
        
        Button(nav_frame, text="Következő >>", command=self.next_duplicate, width=15).pack(side=LEFT, padx=5)
        
        # Műveletek
        action_frame = Frame(bottom_frame)
        action_frame.pack(pady=10)
        
        Button(action_frame, text="Kijelöltek áthelyezése", 
               command=self.move_selected, 
               font=('Arial', 11, 'bold'), width=25).pack(side=LEFT, padx=5)
        
        Button(action_frame, text="Összes kijelölés megfordítása", 
               command=self.toggle_all_selections,
               width=25).pack(side=LEFT, padx=5)
        
    def select_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.selected_folder.set(folder)
            # Megszámoljuk a képeket
            self.count_images_in_folder()
    
    def count_images_in_folder(self):
        folder = self.selected_folder.get()
        if not folder:
            return
        
        image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp'}
        count = 0
        
        try:
            for file in os.listdir(folder):
                file_path = os.path.join(folder, file)
                if os.path.isfile(file_path) and os.path.splitext(file)[1].lower() in image_extensions:
                    count += 1
        except Exception as e:
            print(f"Hiba: {e}")
        
        self.total_files = count
        self.stats_label.config(text=f"Fájlok: {count} | Feldolgozva: 0 | Duplikátum: 0")
        self.progress['maximum'] = count
        self.progress['value'] = 0
        self.progress_label.config(text="0%")
    
    def start_search(self):
        if not self.selected_folder.get():
            messagebox.showerror("Hiba", "Kérem előbb válasszon ki egy mappát!")
            return
        
        self.search_active = True
        self.search_btn.config(state=DISABLED)
        self.stop_btn.config(state=NORMAL)
        self.duplicates = []
        self.current_index = 0
        self.processed_files = 0
        
        # Progress bar reset
        self.progress['value'] = 0
        self.progress_label.config(text="0%")
        
        # Új szálban futtatjuk
        self.search_thread = threading.Thread(target=self.find_duplicates, daemon=True)
        self.search_thread.start()
    
    def stop_search(self):
        self.search_active = False
        self.stop_btn.config(state=DISABLED)
        self.search_btn.config(state=NORMAL)
        self.stats_label.config(text=self.stats_label.cget("text") + " (MEGÁLLÍTVA)")
    
    def update_progress(self):
        """Progress bar frissítése a GUI szálban"""
        if self.total_files > 0:
            progress_value = (self.processed_files / self.total_files) * 100
            self.progress['value'] = self.processed_files
            self.progress_label.config(text=f"{int(progress_value)}%")
            self.stats_label.config(
                text=f"Fájlok: {self.total_files} | Feldolgozva: {self.processed_files} | Duplikátum: {len(self.duplicates)}")
            self.root.update_idletasks()
    
    def find_duplicates(self):
        folder = self.selected_folder.get()
        image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp'}
        
        # Képek gyűjtése CSAK a kiválasztott mappából (alkönyvtárak nélkül)
        image_paths = []
        try:
            for file in os.listdir(folder):
                file_path = os.path.join(folder, file)
                if os.path.isfile(file_path) and os.path.splitext(file)[1].lower() in image_extensions:
                    image_paths.append(file_path)
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Hiba", f"Nem sikerült beolvasni a mappát: {e}"))
            self.search_active = False
            return
        
        self.total_files = len(image_paths)
        
        # GUI frissítése a fő szálban
        self.root.after(0, lambda: self.progress.configure(maximum=self.total_files))
        self.root.after(0, self.update_progress)
        
        # Hash-ek számolása
        hash_dict = {}
        self.processed_files = 0
        
        for path in image_paths:
            if not self.search_active:
                break
            
            try:
                img = Image.open(path)
                # Érzékelő hash (perceptual hash) - jobb a hasonlóság detektálására
                img_hash = str(imagehash.phash(img))
                img.close()  # Fontos: bezárjuk a képet a memória takarékosság miatt
                
                if img_hash in hash_dict:
                    hash_dict[img_hash].append(path)
                else:
                    hash_dict[img_hash] = [path]
                
            except Exception as e:
                print(f"Hiba a {path} feldolgozásakor: {e}")
            
            self.processed_files += 1
            
            # Progress frissítése minden kép után
            if self.processed_files % 5 == 0:  # 5 képenként frissítjük a GUI-t
                self.root.after(0, self.update_progress)
        
        # Utolsó frissítés
        self.root.after(0, self.update_progress)
        
        # Duplikátumok szűrése
        if self.search_active:
            self.duplicates = []
            for h, paths in hash_dict.items():
                if len(paths) > 1:
                    # Fájlinformációk gyűjtése
                    path_info = []
                    for p in paths:
                        try:
                            stat = os.stat(p)
                            path_info.append((
                                p,                    # 0: path
                                stat.st_size,         # 1: size
                                stat.st_mtime,        # 2: modified
                                True                   # 3: keep?
                            ))
                        except:
                            # Ha nem sikerül a stat, akkor is adjunk hozzá alap adatokkal
                            path_info.append((p, 0, 0, True))
                    
                    # Rendezés méret szerint csökkenő sorrendben
                    path_info.sort(key=lambda x: x[1], reverse=True)
                    self.duplicates.append((h, path_info))
            
            duplicates_found = len(self.duplicates)
            
            # Végeredmény megjelenítése
            self.root.after(0, lambda: self.stats_label.config(
                text=f"Fájlok: {self.total_files} | Feldolgozva: {self.processed_files} | Duplikátum: {duplicates_found}"))
            self.root.after(0, self.show_current_duplicate)
            self.root.after(0, lambda: messagebox.showinfo(
                "Kész", f"Vizsgálat kész! {duplicates_found} duplikátum csoport található."))
        
        # Vezérlők visszaállítása
        self.root.after(0, lambda: self.search_btn.config(state=NORMAL))
        self.root.after(0, lambda: self.stop_btn.config(state=DISABLED))
        self.search_active = False
    
    def show_current_duplicate(self):
        if not self.duplicates:
            self.left_canvas.delete("all")
            self.right_canvas.delete("all")
            self.left_info.delete(1.0, END)
            self.right_info.delete(1.0, END)
            self.left_info.insert(END, "Nincs több duplikátum")
            self.right_info.insert(END, "Nincs több duplikátum")
            self.counter_label.config(text="0/0")
            return
        
        self.counter_label.config(text=f"{self.current_index + 1}/{len(self.duplicates)}")
        
        hash_val, paths = self.duplicates[self.current_index]
        
        if len(paths) >= 2:
            self.display_image(paths[0][0], 'left', paths[0])
            self.display_image(paths[1][0], 'right', paths[1])
    
    def display_image(self, path, side, path_info):
        """Kép megjelenítése és információk mutatása"""
        canvas = self.left_canvas if side == 'left' else self.right_canvas
        info_text = self.left_info if side == 'left' else self.right_info
        
        # Kép betöltése és átméretezés
        try:
            img = Image.open(path)
            
            # Méretarányos átméretezés
            canvas_width = 400
            canvas_height = 300
            
            img.thumbnail((canvas_width, canvas_height), Image.Resampling.LANCZOS)
            
            # Átalakítás Tkinter számára
            photo = ImageTk.PhotoImage(img)
            img.close()  # Bezárjuk a képet
            
            # Cache-elés, hogy ne tűnjön el
            if side == 'left':
                self.left_photo = photo
            else:
                self.right_photo = photo
            
            # Megjelenítés
            canvas.delete("all")
            canvas.create_image(canvas_width//2, canvas_height//2, image=photo, anchor=CENTER)
            
            # Fájlinformációk
            info_text.delete(1.0, END)
            
            filename = os.path.basename(path)
            size_mb = path_info[1] / (1024*1024)
            try:
                mod_time = datetime.fromtimestamp(path_info[2]).strftime("%Y-%m-%d %H:%M:%S")
            except:
                mod_time = "Ismeretlen"
            
            status = "MEGTARTJUK" if path_info[3] else "ÁTHELYEZENDŐ"
            status_color = "green" if path_info[3] else "red"
            
            info = f"Fájlnév: {filename}\n"
            info += f"Méret: {size_mb:.2f} MB\n"
            info += f"Módosítás: {mod_time}\n"
            
            # Státusz színesen
            info_text.insert(END, f"Fájlnév: {filename}\n")
            info_text.insert(END, f"Méret: {size_mb:.2f} MB\n")
            info_text.insert(END, f"Módosítás: {mod_time}\n")
            info_text.insert(END, f"Státusz: ")
            info_text.insert(END, status, status)
            info_text.insert(END, f"\nHash: {self.duplicates[self.current_index][0][:8]}...")
            
            # Státusz tag létrehozása a színezéshez
            info_text.tag_configure("green", foreground="green", font=('Courier', 9, 'bold'))
            info_text.tag_configure("red", foreground="red", font=('Courier', 9, 'bold'))
            
        except Exception as e:
            canvas.delete("all")
            canvas.create_text(200, 150, text=f"Hiba a kép betöltésekor:\n{str(e)}", 
                             fill="red", width=380)
            info_text.delete(1.0, END)
            info_text.insert(END, f"Hiba: {str(e)}")
    
    def keep_current(self, side):
        if not self.duplicates:
            return
        
        hash_val, paths = self.duplicates[self.current_index]
        
        if side == 'left':
            # Bal oldali marad, jobb oldali megy
            paths[0] = (paths[0][0], paths[0][1], paths[0][2], True)   # marad
            paths[1] = (paths[1][0], paths[1][1], paths[1][2], False)  # megy
        else:
            # Jobb oldali marad, bal oldali megy
            paths[0] = (paths[0][0], paths[0][1], paths[0][2], False)  # megy
            paths[1] = (paths[1][0], paths[1][1], paths[1][2], True)   # marad
        
        # Frissítjük a megjelenítést
        self.display_image(paths[0][0], 'left', paths[0])
        self.display_image(paths[1][0], 'right', paths[1])
    
    def toggle_all_selections(self):
        """Az összes kijelölés megfordítása az aktuális csoportban"""
        if not self.duplicates:
            return
        
        hash_val, paths = self.duplicates[self.current_index]
        
        # Minden path esetén megfordítjuk a keep értéket
        for i in range(len(paths)):
            paths[i] = (paths[i][0], paths[i][1], paths[i][2], not paths[i][3])
        
        # Frissítjük a megjelenítést
        if len(paths) >= 2:
            self.display_image(paths[0][0], 'left', paths[0])
            self.display_image(paths[1][0], 'right', paths[1])
    
    def prev_duplicate(self):
        if self.duplicates and self.current_index > 0:
            self.current_index -= 1
            self.show_current_duplicate()
    
    def next_duplicate(self):
        if self.duplicates and self.current_index < len(self.duplicates) - 1:
            self.current_index += 1
            self.show_current_duplicate()
    
    def move_selected(self):
        if not self.duplicates:
            messagebox.showinfo("Info", "Nincsenek duplikátumok.")
            return
        
        target_folder = os.path.join(self.selected_folder.get(), '_duplikatum')
        os.makedirs(target_folder, exist_ok=True)
        
        moved_count = 0
        for hash_val, paths in self.duplicates:
            for path, size, mtime, keep in paths:
                if not keep:
                    try:
                        filename = os.path.basename(path)
                        target_path = os.path.join(target_folder, filename)
                        
                        # Ha már létezik ilyen nevű fájl
                        counter = 1
                        while os.path.exists(target_path):
                            name, ext = os.path.splitext(filename)
                            target_path = os.path.join(target_folder, f"{name}_{counter}{ext}")
                            counter += 1
                        
                        shutil.move(path, target_path)
                        moved_count += 1
                    except Exception as e:
                        print(f"Hiba a {path} áthelyezésekor: {e}")
        
        messagebox.showinfo("Kész", f"{moved_count} fájl áthelyezve a '_duplikatum' mappába.")
        
        # Újrakeresés
        if messagebox.askyesno("Újrakeresés", "Szeretné újra elvégezni a keresést?"):
            self.start_search()

if __name__ == "__main__":
    root = Tk()
    app = DuplicateImageFinder(root)
    root.mainloop()