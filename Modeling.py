#MCS 481 Final Project - Fall 2026 - Recreation of FAA Solar Radiation Alert Map
#modeling code 

import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
import re
import csv
import os
import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import Delaunay as DelaunayTriangulation
from scipy.spatial import Voronoi as VoronoiDiagram
from scipy.spatial import cKDTree
import cartopy.crs as ccrs
import cartopy.feature as cfeature
from scipy.interpolate import LinearNDInterpolator

project_folder = Path(__file__).resolve().parent.parent

output_folder = project_folder / "Results"

output_folder.mkdir(parents=True, exist_ok=True)

"""
print("Output folder:", output_folder.resolve())
print("Folder exists:", output_folder.is_dir())
print("Folder writable:", os.access(output_folder, os.W_OK))

test_file = output_folder / "test.txt"
try:
    with open(test_file, "w") as file:
        file.write("Testing output folder")
    print("Output folder test successful!")
    test_file.unlink()
except OSError as error:
    print("Output folder error:", error)""" #error handling section 


cities = {"Chicago": [41.8781, -87.6298],
          "New York": [40.7128, -74.0060],
          "Los Angeles": [34.0522, -118.2437],
          "London": [51.5072, -0.1276],
          "Tokyo": [35.6762, 139.6503],
          "Sydney": [-33.8688, 151.2093],
          "Anchorage": [61.2181, -149.9003],
          "Honolulu": [21.3099, -157.8581],
          "Buenos Aires": [-34.6037, -58.3816],
          "Johannesburg": [-26.2041, 28.0473],
          "Cape Town": [-33.9249, 18.4241],
          "Moscow": [55.7558, 37.6173],
          "Beijing": [39.9042, 116.4074],
          "Singapore": [1.3521, 103.8198]}

def normalize_filename(filename):
    name = Path(filename).stem
    name = re.sub(r"\(\d+\)$", "", name)
    name = re.sub(r"_I$", "", name, flags=re.IGNORECASE)
    return name

def read_data(deg_file, dat_file):
    def convert_coordinate(degrees, minutes, direction):
        coordinate = float(degrees) + float(minutes) / 60
        if direction.upper() in ("S", "W"):
            coordinate *= -1
        return coordinate

    def read_starting_coordinates(deg_file):
        with open(deg_file, "r", encoding="utf-8") as file:
            lines = file.readlines()
        first_point = next(csv.reader([lines[2]]))
        latitude = convert_coordinate(first_point[0],
                                      first_point[1],
                                      first_point[2])
        longitude = convert_coordinate(first_point[3],
                                       first_point[4],
                                       first_point[5])
        return latitude, longitude

    def read_total_dose(dat_file):
        with open(dat_file, "r", encoding="utf-8") as file:
            content = file.read()
        match = re.search(
            r"([+-]?\d+(?:\.\d*)?(?:[Ee][+-]?\d+)?)"
            r"\s+TOTAL\s+microGy",
            content,
            re.IGNORECASE)
        if not match:
            raise ValueError(
                f"Total dose not found in {dat_file}")
        return float(match.group(1))

    latitude, longitude = read_starting_coordinates(deg_file)
    total_dose = read_total_dose(dat_file)
    return latitude, longitude, total_dose

def find_flight_files(folder):
    deg_files = {}
    dat_files = {}
    for file in folder.rglob("*"):
        if not file.is_file():
            continue
        if file.suffix.upper() == ".DEG":
            key = normalize_filename(file)
            if key in deg_files:
                raise ValueError(
                    f"Duplicate DEG file for {key} in {folder}")
            deg_files[key] = file
        elif file.suffix.upper() == ".DAT":
            if not file.stem.upper().endswith("_I"):
                #in an ideal world this will be changeable to different particle types
                #but I don't currently have time for that so we are just doing total 
                continue
            key = normalize_filename(file)
            if key in dat_files:
                raise ValueError(
                    f"Duplicate total DAT file for {key} in {folder}" )
            dat_files[key] = file
    return deg_files, dat_files

def process_flight(deg_file, dat_file):
    latitude, longitude, total_dose = read_data(deg_file, dat_file)
    flight_name = normalize_filename(deg_file)
    return {"Flight": flight_name,
            "Starting Latitude": latitude,
            "Starting Longitude": longitude,
            "Total Dose (microGy)": total_dose}
            #also in an ideal world this would be variable depending on dose type measured
            #but I don't have time for that 

def plot_radiation_data(df, output_folder):
    vmin = df["Total Dose (microGy)"].min()
    vmax = df["Total Dose (microGy)"].max()
    plt.figure(figsize=(14, 8))
    scatter = plt.scatter(df["Starting Longitude"],
                          df["Starting Latitude"],
                          c=df["Total Dose (microGy)"],
                          cmap="turbo",
                          vmin=vmin,
                          vmax=vmax,
                          s=50,
                          edgecolors="black")
    for city, (latitude, longitude) in cities.items():
        plt.scatter(longitude,
                    latitude,
                    color="white",
                    edgecolors="black",
                    marker=".",
                    s=120,
                    zorder=5)
        plt.annotate(city,
                     (longitude, latitude),
                     fontsize=10,
                     xytext=(5, 5),
                     textcoords="offset points")
    plt.colorbar(scatter,
                 label="Total Dose (microGy)")
    plt.xlabel("Longitude (degrees)")
    plt.ylabel("Latitude (degrees)")
    plt.title("Radiation Dose Zones")
    plt.xlim(-180, 180)
    plt.ylim(-90, 90)
    plt.xticks(range(-180, 181, 30))
    plt.yticks(range(-90, 91, 10))
    plt.grid(alpha=0.3)
    plt.tight_layout()
    #plot_file = output_folder / "radiation_points.png" 
    #plt.savefig(plot_file, dpi=300)
    #this ^ stoppped working so used a the other plot_file line (below)
    plot_file = output_folder.resolve() / "radiation_points.png"
    print("Saving image to:", repr(str(plot_file)))
    try:
        plt.savefig(str(plot_file), dpi=300)
        print(f"\nSaved to: {plot_file}")
    except OSError as error:
        print(f"\nERROR saving image: {error}")
        raise
        print(f"\nSaved to: {plot_file}")
    plt.show()
    plt.close()

def plot_interpolation(df, grid_dose, method, output_folder):
    longitude = df["Starting Longitude"].to_numpy()
    latitude = df["Starting Latitude"].to_numpy()
    dose = df["Total Dose (microGy)"].to_numpy() #in an ideal world, variable dose units 
    lon_grid = np.linspace(-180, 180, 720)
    lat_grid = np.linspace(-90, 90, 360)
    plt.figure(figsize=(14, 8))
    image = plt.imshow(grid_dose,
                       extent=[-180, 180, -90, 90],
                       origin="lower",
                       cmap="turbo",
                       vmin=dose.min(),
                       vmax=dose.max(),
                       aspect="auto")
    plt.scatter(longitude,
                latitude,
                c=dose,
                cmap="turbo",
                vmin=dose.min(),
                vmax=dose.max(),
                edgecolors="black",
                s=15)

    for city, (city_lat, city_lon) in cities.items():
        plt.scatter(city_lon,
                    city_lat,
                    color="white",
                    edgecolors="black",
                    marker=".",
                    s=120,
                    zorder=5)
        plt.annotate(city,
                     (city_lon, city_lat),
                     fontsize=9,
                     xytext=(5, 5),
                     textcoords="offset points")
    plt.colorbar(image, label="Total Dose (microGy)") #same ideal world situation
    plt.xlabel("Longitude (degrees)")
    plt.ylabel("Latitude (degrees)")
    plt.title(f"Radiation Dose Zone Interpolation - {method}")
    #same plotting basics are used for each modeling method
    plt.xlim(-180, 180)
    plt.ylim(-90, 90)
    plt.xticks(range(-180, 181, 30))
    plt.yticks(range(-90, 91, 10))
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plot_file = output_folder / f"radiation_{method.lower()}.png"
    #in an ideal world there would be a designation between altitudes in the file name
    #but that would also involve making a loop to repeat all the modeling stuff for all altitudes 
    plt.savefig(plot_file, dpi=300)
    print(f"\nSaved to: {plot_file}")
    plt.show()
    plt.close()

def Delaunay(df, output_folder):
    longitude = df["Starting Longitude"].to_numpy()
    latitude = df["Starting Latitude"].to_numpy()
    dose = df["Total Dose (microGy)"].to_numpy()
    points = np.column_stack((longitude, latitude))
    triangulation = DelaunayTriangulation(points)
    interpolator = LinearNDInterpolator(triangulation,
                                        dose,
                                        fill_value=np.nan)
    lon_grid = np.linspace(-180, 180, 720)
    lat_grid = np.linspace(-90, 90, 360)
    lon_mesh, lat_mesh = np.meshgrid(lon_grid, lat_grid)
    grid_dose = interpolator(lon_mesh, lat_mesh)
    plot_interpolation(df, grid_dose, "Delaunay", output_folder)

def Voronoi(df, output_folder):
    longitude = df["Starting Longitude"].to_numpy()
    latitude = df["Starting Latitude"].to_numpy()
    dose = df["Total Dose (microGy)"].to_numpy() #same ideal world situation
    points = np.column_stack((longitude, latitude))
    tree = cKDTree(points) #uses the same kd tree modules 
    lon_grid = np.linspace(-180, 180, 720)
    lat_grid = np.linspace(-90, 90, 360)
    lon_mesh, lat_mesh = np.meshgrid(lon_grid, lat_grid)
    grid_points = np.column_stack((lon_mesh.ravel(),
                                   lat_mesh.ravel()))
    distances, nearest_indices = tree.query(grid_points)
    grid_dose = dose[nearest_indices]
    grid_dose = grid_dose.reshape(lon_mesh.shape)
    plot_interpolation(df, grid_dose, "Voronoi", output_folder)

def KdTree(df, output_folder):
    longitude = df["Starting Longitude"].to_numpy()
    latitude = df["Starting Latitude"].to_numpy()
    dose = df["Total Dose (microGy)"].to_numpy() #same ideal world situation
    points = np.column_stack((longitude, latitude))
    tree = cKDTree(points)
    lon_grid = np.linspace(-180, 180, 720)
    lat_grid = np.linspace(-90, 90, 360)
    lon_mesh, lat_mesh = np.meshgrid(lon_grid, lat_grid)
    grid_points = np.column_stack((lon_mesh.ravel(),
                                   lat_mesh.ravel()))
    distances, nearest_indices = tree.query(grid_points)
    grid_dose = dose[nearest_indices]
    grid_dose = grid_dose.reshape(lon_mesh.shape)
    plot_interpolation(df, grid_dose, "K-d Tree", output_folder)

def RadiationZones(df, output_folder):

    longitude = df["Starting Longitude"].to_numpy()
    latitude = df["Starting Latitude"].to_numpy()
    dose = df["Total Dose (microGy)"].to_numpy() #again ideal world situation
    points = np.column_stack((longitude, latitude))
    lon_grid = np.linspace(-180, 180, 720)
    lat_grid = np.linspace(-90, 90, 360)
    lon_mesh, lat_mesh = np.meshgrid(lon_grid, lat_grid)
    interpolator = LinearNDInterpolator(points, dose)
    grid_dose = interpolator(lon_mesh, lat_mesh)
    
    #print("\nRadiation Zone Diagnostics") #error handling
    #print(f"Minimum dose: {np.nanmin(grid_dose):.3f} microGy") #error handling
    #print(f"Maximum dose: {np.nanmax(grid_dose):.3f} microGy") #error handling
    
    blue_level = 4.5
    green_level = 5.5
    yellow_level = 7.0
    red_level = 8.5
    #these levels depend on dose units and correspond with the plateau regions in the modeling images
    #the levels are used for the map overlay 

    #print(f"Blue threshold: {blue_level}") #error handling
    #print(f"Green threshold: {green_level}") #error handling
    #print(f"Yellow threshold: {yellow_level}") #error handling
    #print(f"Red threshold: {red_level}") #error handling

    contour_levels = [blue_level,
                      green_level,
                      yellow_level,
                      red_level]
    contour_colors = ["blue",
                      "green",
                      "yellow",
                      "red"]
    fig = plt.figure(figsize=(16, 9))
    ax = plt.axes(projection=ccrs.PlateCarree())
    ax.set_global()
    ax.add_feature(cfeature.LAND, #creates the map of earth for the map overlay
                   facecolor="white",
                   edgecolor="black",
                   linewidth=0.6)
    ax.add_feature(cfeature.OCEAN,
                   facecolor="white")
    ax.coastlines(linewidth=0.6)
    ax.gridlines(draw_labels=True,
                 linewidth=0.4,
                 alpha=0.4,
                 linestyle="--")
    contours = ax.contour(lon_mesh, #determines where the lines will go 
                          lat_mesh,
                          grid_dose,
                          levels=contour_levels,
                          colors=contour_colors,
                          linewidths=2,
                          alpha=0,
                          transform=ccrs.PlateCarree())
    # ^ also part of the removal of the extra stuff between lines 

    for i, level in enumerate(contour_levels): #determines the northern and southern lines separately
        segments = contours.allsegs[i]
        northern_segments = []
        southern_segments = []
        for segment in segments:
            if len(segment) < 2:
                continue
            mean_latitude = np.mean(segment[:, 1])
            differences = np.diff(segment, axis=0)
            length = np.sum(np.sqrt(np.sum(differences ** 2, axis=1)))
            if mean_latitude > 0:
                northern_segments.append((length, segment))
            elif mean_latitude < 0:
                southern_segments.append((length, segment))
        if northern_segments:
            northern_segments.sort(
                key=lambda x: x[0],
                reverse=True)
            north_line = northern_segments[0][1]
            ax.plot(north_line[:, 0],
                    north_line[:, 1],
                    color=contour_colors[i],
                    linewidth=2,
                    transform=ccrs.PlateCarree(),
                    zorder=5)
        else:
            print(
                f"WARNING: No northern contour found "
                f"for {contour_colors[i]}") #error handling
        if southern_segments:
            southern_segments.sort(
                key=lambda x: x[0],
                reverse=True)
            south_line = southern_segments[0][1]
            ax.plot(south_line[:, 0],
                    south_line[:, 1],
                    color=contour_colors[i],
                    linewidth=2,
                    transform=ccrs.PlateCarree(),
                    zorder=5)
        else:
            print(
                f"WARNING: No southern contour found "
                f"for {contour_colors[i]}") #error handling
        print(f"{contour_colors[i].capitalize()} boundaries: "
              f"North = {len(northern_segments)}, "
              f"South = {len(southern_segments)}")
    plt.title("Radiation Zone Regions",
              fontsize=16)
    plt.tight_layout()
    plot_file = output_folder / "radiation_zones.png"
    plt.savefig(plot_file,
                dpi=300,
                bbox_inches="tight")
    print(f"\nSaved to: {plot_file}")
    plt.show()
    plt.close()
    #also in an ideal world I would have gone through and added time to each close
    #I had to manually close each image
    #so in the ideal world I would have fixed that 

if __name__ == "__main__":
    print("Enter names of folders containing files already run in CARI-7")
    quadrant_folders = {}
    for i in range(1, 5):
        while True:
            folder_path = input(f"Enter Quadrant {i} results folder: "
            ).strip().strip('"')
            folder = Path(folder_path)
            if folder.is_dir():
                quadrant_folders[i] = folder
                break
            else:
                print("\nERROR: Folder not found.")
                print("Please enter a valid folder path.\n")
    results = []
    print()
    for quadrant, folder in quadrant_folders.items():
        print(f"Processing quadrant {quadrant}... ")
        deg_files, dat_files = find_flight_files(folder)
        print(f"DEG files found: {len(deg_files)}")
        print(f"Total DAT files found: {len(dat_files)}")
        matched = 0
        for flight_name, deg_file in deg_files.items():
            if flight_name not in dat_files:
                print(f"Missing total DAT file: {flight_name}")
                continue
            dat_file = dat_files[flight_name]
            try:
                flight_data = process_flight(deg_file, dat_file)
                flight_data["Quadrant"] = quadrant
                results.append(flight_data)
                matched += 1
            except Exception as error:
                print(f"ERROR processing {flight_name}: {error}")
        print(f"Matched flights in Quadrant {quadrant}: "
              f"{matched} \nComplete \n")
    if not results:
        print("No data found")
        print("Check your folder paths and filenames.")
        raise SystemExit
    df = pd.DataFrame(results)
    df = df[["Quadrant",
             "Flight",
             "Starting Latitude",
             "Starting Longitude",
             "Total Dose (microGy)"]]
    output_file = output_folder / "radiation_points.csv"
    df.to_csv(output_file, index=False)
    print(f"\nTotal flights processed: {len(df)}")
    for i in range(1, 5):
        count = len(df[df["Quadrant"] == i])
        print(f"Quadrant {i}: {count} flights")
    plot_radiation_data(df, output_folder)
    Delaunay(df, output_folder)
    Voronoi(df, output_folder)
    KdTree(df, output_folder)
    RadiationZones(df, output_folder)



#units change based on dose type calculated in cari-7
#but I don't have time to write a section for that nor do I have an extra 13 hours to rerun all the data

#most of the comments are just for context
#the overarching goal is that this would work in conjuction with the cari7 automation script and the simulation script
#using pyautogui I would be able to just run this script and it would search in folders for specific things
#basically I would want to automate this so all I have to do is enter things in the terminal and not do a ton of background stuff
#but that level of automation is far beyond the scope of this project to date (Fall 2026)
#I will make note of any automation updates either in a comment block or in my GitHub (in theory...)

#In summary - I wrote this script to focus on the modeling part not the physics part
#there are a lot of things I would change if I was to use this code more often/for a physics thing 
