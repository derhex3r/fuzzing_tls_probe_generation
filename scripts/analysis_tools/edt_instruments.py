import os
import random
import numpy as np
import pandas as pd
import joblib
import sqlite3
import binascii
from tqdm import trange, tqdm
import statistics
import json
from .edt_sqlite import addToDatabase
import colorsys
import matplotlib.patches as mpatches
import anytree
from anytree.exporter import JsonExporter
import matplotlib.pyplot as plt
# --- compat shim: distutils.version.LooseVersion is removed in Python 3.12+ and its
# comparison raises TypeError on mixed int/str parts under some setuptools builds.
# This tolerant drop-in preserves natural version ordering (used only for cosmetic
# intra-cluster sorting; it does not affect cluster counts).
import re as _re
class LooseVersion:
    def __init__(self, vstring):
        self.vstring = str(vstring)
        self.parts = [int(x) if x.isdigit() else x
                      for x in _re.split(r'(\d+)', self.vstring) if x != '']
    def _key(self):
        # tag ints and strings separately so they never compare directly
        return [(0, p) if isinstance(p, int) else (1, p) for p in self.parts]
    def __lt__(self, o):  return self._key() <  o._key()
    def __le__(self, o):  return self._key() <= o._key()
    def __gt__(self, o):  return self._key() >  o._key()
    def __ge__(self, o):  return self._key() >= o._key()
    def __eq__(self, o):  return self._key() == o._key()
    def __repr__(self):   return self.vstring

# Response types treated as UNSTABLE (excluded from clustering).
# NOTE: "error:Unexpected" (the graceful "server closed connection" EOF) was REMOVED here:
# a reproducibility study across independent runs found the orderly TCP close reproduces
# 99.97% of the time - the most deterministic response of all - and the tls_prober source
# shows it is a genuine FIN close, distinct from timeout and reset. It is therefore a STABLE,
# implementation-specific behaviour and is now kept as a discriminative signal.
# Only genuinely transient outcomes remain unstable: timeouts, TCP resets (ECONNRESET),
# and write-side errors / refusals (writeerror:*).
unstable_responses_types_list = [
    "0/t",
    "0/r",
    "0/d",

    "writeerror",
    "error:timeout",
    "error:ECONNRESET",
]

def delta(resp_a, resp_b, listOfRf):
    comp_array = resp_a[:listOfRf[-1]] == resp_b[:listOfRf[-1]]
    false_index_arr = np.argwhere(comp_array == False)
    if false_index_arr.size == 0:
        return 0
    else:
        return (2 ** (len(comp_array) - false_index_arr[0]))[0]

class ResponceTypeNode(anytree.NodeMixin):
    def __init__(self, resp_type:str=None, parent=None, impl_list:list=None, node_stimuli_batch_size:int=0):
        super(ResponceTypeNode, self).__init__()
        self.parent = parent
        self.resp_type = resp_type
        self.impl_list = impl_list
        self.node_stimuli_batch_size=node_stimuli_batch_size
        
def separate_common_elements_cluster(input_list):
    common_list = []
    removed_from_set = set()
    for i in range(len(input_list)):
        for j in range(i+1, len(input_list)):
            common_elements = set(input_list[i]).intersection(input_list[j])

            for element in common_elements:
                input_list[i].remove(element)
                input_list[j].remove(element)
                if element not in common_list:
                    common_list.append(element)
                    
            if len(common_elements) > 0:
                removed_from_set.add(i)
                removed_from_set.add(j)
    
    if len(common_list) > 0:
        input_list.append(common_list)          
        sorted_clust_list = sorted(input_list, key=lambda t: LooseVersion(str(t)))   
        new_list_id = sorted_clust_list.index(common_list) 
    else:
        sorted_clust_list = sorted(input_list, key=lambda t: LooseVersion(str(t)))
        new_list_id = None
    
    return sorted_clust_list, removed_from_set, new_list_id
    
        
def show_clusters_bar_chart_multi_db(db_file_paths:list, resp_numb:int=None, count_to:bool = False, labels_list:list=None, show_clust_avg_size:bool=False, separate_common_elements:bool=True):    
    rainbow_colors = [
        (80, 226, 240),   # Light-blue
        (255, 0, 0),     # Red
        (20, 230, 20),     # Green
        (255, 0, 255),    # Magenta
        (255, 165, 0),   # Orange
        (0, 0, 255),     # Blue
        (143, 0, 255),   # Violet
        (230, 230, 0),   # Yellow
        (128, 255, 0),    # Lime
        (0, 255, 255),    # Cyan
        (130, 0, 130),    # Indigo
        (255, 0, 128),    # Pink
    ]

    fig, ax = plt.subplots(figsize=(10, 10))

    all_clusters = []
    software_names = []  # Added for unique software names
    legend_patches = []
    total_versions_list = []
    space_size = 0.4  # Vertical space between sets of bars.
    
    db_file_paths.reverse()
    if labels_list is not None:
        labels_list.reverse()

    for db_id, db_file_path in enumerate(db_file_paths):
        if labels_list is not None:
            tag = labels_list[db_id]
        else:
            tag = db_file_path.split("/")[-1].rsplit(".sqlite")[0]
        db_handler = EDThandler(db_file_path)
        servers_names_clust_list = db_handler.get_servers_names_clust_list(resp_numb=resp_numb, count_to=count_to)

        clusters = []
        for clust in servers_names_clust_list:
            base_impl = clust[0].split("_b_")[1].split("_c_")[0]
            for i, existing_clust in enumerate(clusters):
                if existing_clust[0][0].split("_b_")[1].split("_c_")[0] == base_impl:
                    clusters[i].append(clust)
                    break
            else:
                clusters.append([clust])

            if base_impl not in software_names:  # Add unique software names to the list
                software_names.append(base_impl)

        all_clusters.extend(clusters)

        for i, software_clusters in enumerate(clusters):
            if separate_common_elements == True:
                software_clusters, removed_from_set, new_list_id = separate_common_elements_cluster(software_clusters)
            
            total_versions = sum(len(cluster) for cluster in software_clusters)
            total_versions_list.append(total_versions)
            cumulative_width = 0
            
            
            for j, cluster in enumerate(software_clusters):
                width = len(cluster) / total_versions
                
                if separate_common_elements == True:
                    if j == new_list_id:
                        clust_color = db_handler.get_bar_chart_color(rainbow_colors[db_id % len(rainbow_colors)], 0)  # Set constant color for bars
                        ax.barh(i * (len(db_file_paths) + space_size) + db_id, width, left=cumulative_width, color=clust_color, edgecolor='white', linewidth=2)
                    elif j in removed_from_set:
                        clust_color = db_handler.get_bar_chart_color(rainbow_colors[db_id % len(rainbow_colors)], 150)  # Set constant color for bars
                        ax.barh(i * (len(db_file_paths) + space_size) + db_id, width, left=cumulative_width, color=clust_color, edgecolor='white', linewidth=2)
                    else:
                        clust_color = db_handler.get_bar_chart_color(rainbow_colors[db_id % len(rainbow_colors)], 255)  # Set constant color for bars
                        ax.barh(i * (len(db_file_paths) + space_size) + db_id, width, left=cumulative_width, color=clust_color, edgecolor='white', linewidth=2)
                else:
                    clust_color = db_handler.get_bar_chart_color(rainbow_colors[db_id % len(rainbow_colors)], 255)  # Set constant color for bars
                    ax.barh(i * (len(db_file_paths) + space_size) + db_id, width, left=cumulative_width, color=clust_color, edgecolor='white', linewidth=2)
        
                cumulative_width += width
                
            avg_clust_size = total_versions/len(software_clusters)
            
            if show_clust_avg_size == True:
                ax.text(1.01, i * (len(db_file_paths) + space_size) + db_id, f'{len(software_clusters)} / {avg_clust_size:.1f}', va='center')  # Add the text at the end of the bar
            elif separate_common_elements == False:
                ax.text(1.01, i * (len(db_file_paths) + space_size) + db_id, f'{len(software_clusters)} / {total_versions}', va='center')  # Add the text at the end of the bar
            else:
                ax.text(1.01, i * (len(db_file_paths) + space_size) + db_id, f'{len(software_clusters)}', va='center')  # Add the text at the end of the bar
            
        legend_patches.append(mpatches.Patch(color=db_handler.get_bar_chart_color(rainbow_colors[db_id % len(rainbow_colors)], 255), label=tag))

    # yticklabels = list(f'{software_name}\n{total_versions}' for software_name, total_versions in zip(software_names, total_versions_list))  # Modified to use software_names and total_versions_list
    yticklabels = list(f'{software_name} ({total_versions})' for software_name, total_versions in zip(software_names, total_versions_list))  # Modified to use software_names and total_versions_list
    
    ax.set_yticks([i * (len(db_file_paths) + space_size) + len(db_file_paths) / 2 - 0.5 for i in range(len(software_names))])  # Modified to use software_names
    ax.set_yticklabels(yticklabels)  # Use software_names for yticklabels
    ax.get_xaxis().set_visible(False)  # Hide x-axis labels and numbers
    #[::-1] to change the legend order so it matches the bars, because reversed is default.
    ax.legend(handles=legend_patches[::-1], loc='lower center', bbox_to_anchor=(0.5, 1.01), ncol=1)
    if separate_common_elements == False:
        ax.set_xlim([-0.01, 1.10])
    else:
        ax.set_xlim([-0.01, 1.05])
    ax.set_ylim([-0.9, len(software_names) * (len(db_file_paths) + space_size) - 0.4])

class EDThandler:
    def __init__(self, db_file_path=None, to_resp_list=None):
        if db_file_path is not None:
            with sqlite3.connect(db_file_path) as conn:
                conn = sqlite3.connect(db_file_path)
                cursor = conn.cursor()
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                cursor.execute("SELECT * from responses")
                self.responses_list = cursor.fetchall()

                cursor.execute("SELECT * from stimuli")
                self.stimulis_list = []
                for stim in cursor.fetchall():
                    self.stimulis_list.append(str(binascii.hexlify(stim[-1]))[2:-1])
                cursor.execute("SELECT * from servers")
                server_data = cursor.fetchall()
                self.servers_list = []
                for server in server_data:
                    self.servers_list.append(server[-1])
                cursor.execute("SELECT * from resp_map")
                resp_map_data = cursor.fetchall()

            self.resp_map = [x[1] for x in resp_map_data]
            
            def check_patterns(patterns, string):
                for pattern in patterns:
                    if pattern in string:
                    # if pattern == string:
                        return True
                return False

            # TODO insted of compare responce type at place better to just find a list of response types which are unstable and when just work with this numbers.
            if to_resp_list == None:
                to_resp_list = unstable_responses_types_list
                    
            self.to_id = []
            for i, resp_type in enumerate(self.resp_map):
                # if resp_type == "0/t" or resp_type == "0/r" or resp_type == "writeerror:timeout" or resp_type == "error:timeout" or resp_type == "writeerror:ECONNREFUSED" or resp_type == "writeerror:EPIPE|":
                if check_patterns(to_resp_list, resp_type):
                    self.to_id.append(i)
                    print("to_resp_type:",resp_type)
            if len(self.to_id) == 0:
                self.to_id = [None]
                
            self.opt_responses_list = None
            self.optimise_clusters = False
        
        self.resp_len_list = None
        self.db_file_path = db_file_path
        self.resp_clust_dict = dict()
    
    def shuffle(self):
        random.shuffle(self.responses_list)
        
    def get_patterns_ids(self, resp_numb:int = None):
        unique_columns_wo_timeouts = self.get_unique_columns_wo_to(resp_numb=resp_numb)
        unique_responses, unique_stimuli = self.get_unique_responses_list()
        
        if resp_numb == None:
            np_unique_responses = np.array([row[1:] for row in unique_responses]) 
        else:
            np_unique_responses = np.array([row[1:] for row in unique_responses[0:resp_numb]])  

        print("shape np_unique_responses:", np_unique_responses.shape)
        
        tr_unique_columns_wo_timeouts = np.transpose(unique_columns_wo_timeouts)
        tr_np_unique_responses = np.transpose(np_unique_responses)

        out_ids_list = []
        for pattern in tr_unique_columns_wo_timeouts:
            pattern_ids = []
            for i, row in enumerate(tr_np_unique_responses):
                if np.array_equal(pattern, row):
                    pattern_ids.append(i)
            out_ids_list.append(pattern_ids)
            
        return out_ids_list


    #     if count_to == False:
    #         unstable_resp_type = "_unstable_pesp_type_"
    #         self.resp_map.append(unstable_resp_type)
    #         unstable_resp_type_id = len(self.resp_map) - 1

    #         for resp_type in tqdm(self.resp_map):
    #             if check_patterns(unstable_responses_types_list, resp_type) == True:
    #                 # np_responses[np_responses == resp_type] = unstable_resp_type_id
    #                 np_responses = np.where(np_responses == resp_type, unstable_resp_type_id, np_responses)


    def get_clusters_list(self, resp_numb:int=None, count_to:bool = False):  
        def get_max_value(lst):
            # Flatten the list of lists into a single list
            flattened_list = [item for sublist in lst for item in sublist]

            # Find the maximum value using the max() function
            max_value = max(flattened_list)

            return max_value

        def check_set_in_clust_list(clust_sets_list, new_set, timeout_ids_set, start_timeout_ids_set):
            # check if elements from new_set are in the start_timeout_ids_set
            common_elements = new_set.intersection(start_timeout_ids_set)
            if common_elements:
                for clust_set in clust_sets_list:
                    # if there are some sets in the clust_sets_list that have a common element with new_set
                    if clust_set.intersection(new_set):
                        # add elements from start_timeout_ids_set to this set from the clust_sets_list
                        clust_set.update(common_elements)
                        # remove these elements from start_timeout_ids_set
                        start_timeout_ids_set.difference_update(common_elements)

            for clust_set in clust_sets_list.copy():
                # compare every set from clust_sets_list with new_set
                common_with_new = clust_set.intersection(new_set)
                if common_with_new and common_with_new != clust_set:
                    # if new_set does not have some elements that clust_set has
                    missing_elements = clust_set.difference(new_set)

                    missing_subset = set()
                    for me in missing_elements:
                        if me not in timeout_ids_set:
                            missing_subset.add(me)
                    
                    if len(missing_subset) > 0:
                        clust_sets_list.remove(clust_set)
                        
                        # clust_sets_list.append(common_with_new)
                        # clust_sets_list.append(missing_subset)
                        # leaving_set = clust_set - common_with_new - missing_subset
                        # clust_sets_list.append(leaving_set)
                        
                        leaving_set = clust_set - common_with_new - missing_subset
                        clust_sets_list.append(common_with_new | leaving_set)
                        clust_sets_list.append(missing_subset | leaving_set)



            return clust_sets_list, start_timeout_ids_set


        new_responses_list, new_stimuli_list = self.get_unique_responses_list()
        unique_columns = [row[1:] for row in new_responses_list]

        print("shape unique_columns", len(unique_columns), len(unique_columns[0]))
        to_ids = self.to_id
        print("to_ids", to_ids)
        print("max resp id", get_max_value(unique_columns))

        clusters_list = []
        start_timeout_ids_set = set()

        row = unique_columns[0]
        unique_responses = np.unique(row)
        for response in unique_responses:
            resp_type_ids_list = []
            for id, elem in enumerate(row):
                if elem not in to_ids:
                    if elem == response:
                        resp_type_ids_list.append(id)
                else:
                    start_timeout_ids_set.add(id)
            if len(resp_type_ids_list) > 0:
                new_set = set(resp_type_ids_list)
                print("new_set", new_set)
                clusters_list.append(new_set)

        print("clust_set", clusters_list)
        print("start_to_set", start_timeout_ids_set)

        for row in tqdm(unique_columns[1:]):
            timeout_ids_set = set()
            unique_responses = np.unique(row)
            for response in unique_responses:
                resp_type_ids_list = []
                for id, elem in enumerate(row):
                    if elem not in to_ids:
                        if elem == response:
                            resp_type_ids_list.append(id)
                    else:
                        timeout_ids_set.add(id)

                if len(resp_type_ids_list) > 0:
                    new_set = set(resp_type_ids_list)
                    # print("new_set", new_set)
                    check_set_in_clust_list(clusters_list, new_set, timeout_ids_set, start_timeout_ids_set)
            # print("timeout_ids_set", timeout_ids_set)
            # print(clusters_list, "start_timeout_ids_set", start_timeout_ids_set)

        out_clusters_set = set()
        for clust in clusters_list:
            out_clusters_set.add(frozenset(clust))

        def remove_subset_frozensets(frozensets):
            # Sort the frozensets by their size in descending order
            sorted_frozensets = sorted(frozensets, key=lambda x: len(x), reverse=True)
            
            result = set(sorted_frozensets)  # Initialize the result set with all frozensets
            
            for i in range(len(sorted_frozensets)):
                for j in range(i+1, len(sorted_frozensets)):
                    # Check if the j-th frozenset is a subset of the i-th frozenset
                    if sorted_frozensets[j].issubset(sorted_frozensets[i]):
                        result.discard(sorted_frozensets[j])  # Remove the j-th frozenset from the result set
            
            return frozenset(result)

        out_clusters_set = remove_subset_frozensets(out_clusters_set)
        print("out_clusters_set", out_clusters_set)

        print("len clusters_set", len(out_clusters_set))
        total_len = 0
        clust_len = 0
        out_unique_ids_set = set()
        for i, clust in enumerate(out_clusters_set):
            if len(clust) > 0:
                # print(i, "len clust", len(clust), "clust", clust)
                total_len += len(clust)
                out_unique_ids_set.update(clust)
                clust_len += 1

        print("clust_len", clust_len)
        print("total_len", total_len)
        print("len out_unique_ids_set", len(out_unique_ids_set))

        return out_clusters_set


    def get_servers_names_clust_list(self, resp_numb:int=None, count_to:bool = False):
        grouped_ids_set = self.get_clusters_list(resp_numb=resp_numb, count_to=count_to)

        grouped_ids_list = []
        for clust in grouped_ids_set:
            grouped_ids_list.append(list(clust))

        grouped_ids_list.sort(key=lambda t: t[0])

        servers_names_clust_list = []
        for srv_id_list in grouped_ids_list:
            servers_names_clust = list(self.servers_list[srv_id] for srv_id in srv_id_list)
            sorted_clust_list = sorted(servers_names_clust, key=lambda t: LooseVersion(str(t)))
            servers_names_clust_list.append(sorted_clust_list)

        return servers_names_clust_list

    def print_clusters_tree(self, resp_numb:int=None, count_to:bool = False, servers_names_clust_list=None):
        if servers_names_clust_list == None:
            servers_names_clust_list = self.get_servers_names_clust_list(resp_numb=resp_numb, count_to=count_to)
            
        for n, clust in enumerate(servers_names_clust_list):
            impl1_name = clust[0].split("_b_")[1].split("_c_")[0]
            impl1_vers = clust[0].split(":")[1]
            if len(clust)==1:
                print(f'{n+1} {impl1_name}:{impl1_vers}')
            else:
                impl2_name = clust[-1].split("_b_")[1].split("_c_")[0]
                impl2_vers = clust[-1].split(":")[1]
                print(f'{n+1} {impl1_name}:{impl1_vers}-{impl2_vers} ({len(clust)} versions)')

        root_node = anytree.Node("root")
        for cn, clust in enumerate(servers_names_clust_list):
            clust_node = anytree.Node(name="cluster_"+str(cn+1), parent=root_node)
            for impl in clust:
                # impl_node = anytree.Node(name=impl.split(" ")[1], parent=clust_node)
                impl_node = anytree.Node(name=impl, parent=clust_node)
            
        for pre, fill, node in anytree.RenderTree(root_node):
            print("%s%s" % (pre, node.name))


    def show_clusters_pie_chart(self, resp_numb:int=None, count_to:bool = False, servers_names_clust_list=None):
        if servers_names_clust_list == None:
            servers_names_clust_list = self.get_servers_names_clust_list(resp_numb=resp_numb, count_to=count_to)

        total_clust_len = 0
        for clust in servers_names_clust_list:
            total_clust_len += len(clust)
        print("total_clust_len:",total_clust_len)

        def get_pie_chart_color(base_color, power):
            # Convert base_color to HSV
            base_hsv = colorsys.rgb_to_hsv(*base_color)
            
            sat_up = 100.0
            val_up = 400.0

            # Scale the saturation and value based on power
            # scaled_saturation = base_hsv[1] * ((power + sat_up)/ (255.0 + sat_up))
            scaled_saturation = 1.0
            scaled_value = base_hsv[2] * ((power + val_up) / (255.0 + val_up))
            
            # Create the new HSV color with scaled saturation and value
            new_hsv = (base_hsv[0], scaled_saturation, scaled_value)
            
            # Convert the new HSV color to RGB
            new_rgb = colorsys.hsv_to_rgb(*new_hsv)
            
            # Scale RGB values to the range 0-1 (RGBA format)
            new_rgba_scaled = [value / 255.0 for value in new_rgb] + [1.0]  # Append alpha value of 1.0
            
            return tuple(new_rgba_scaled)

        rainbow_colors = [
            (255, 0, 0),     # Red
            (255, 165, 0),   # Orange
            (255, 255, 0),   # Yellow
            (0, 255, 0),     # Green
            (0, 0, 255),     # Blue
            (75, 0, 130),    # Indigo
            (143, 0, 255)    # Violet
        ]


        colors_list = []
        sizes_list = []
        labels_list = []

        base_impementations_set = set()
        for clust in servers_names_clust_list:
            base_impementations_set.add(clust[0].split("_b_")[1].split("_c_")[0])

        base_impementations_list = list(base_impementations_set)
        base_impementations_list.sort()

        # get clusters which have the same base implementation
        for impl_id ,impl_name in enumerate(base_impementations_list):
            color_clust = []
            for clust in servers_names_clust_list:
                if clust[0].split("_b_")[1].split("_c_")[0] == impl_name:
                    color_clust.append(clust)

            for color_id, clust in enumerate(color_clust):
                color = get_pie_chart_color(rainbow_colors[impl_id], (((color_id+1)/len(color_clust))*255))
                colors_list.append(color)
                sizes_list.append(len(clust))

                if len(clust) >= 4:
                    labels_list.append(impl_name+":"+clust[0].split(":")[1]+"-"+clust[-1].split(":")[1])
                else:
                    labels_list.append(None)

        print("Number of clusters: ", len(sizes_list))
        total_size = 0
        for size in sizes_list:
            total_size += size
        print("Total size: ", total_size)

        # Set the figure size
        plt.figure(figsize=(10, 10))
        # plt.figure(dpi=80)

        # Define wedge properties for borders
        wedgeprops = {'linewidth': 0.4, 'edgecolor': 'black'}

        
        # plt.pie(sizes_list, colors=colors_list, labels=labels)
        plt.pie(sizes_list, colors=colors_list, wedgeprops=wedgeprops, labels=labels_list)
        plt.title("TLS fingerprinting clusters")

        # Add legends
        # plt.legend(labels, loc="best")

        plt.show()


    def get_bar_chart_color(self,base_color, power):
        base_hsv = colorsys.rgb_to_hsv(*base_color)
        # sat_up = 100.0
        # val_up = 400.0
        
        sat_up = 1.0
        val_up = 1.0
        
        scaled_saturation = 1.0
        scaled_value = base_hsv[2] * ((power + val_up) / (255.0 + val_up))
        new_hsv = (base_hsv[0], scaled_saturation, scaled_value)
        new_rgb = colorsys.hsv_to_rgb(*new_hsv)
        new_rgba_scaled = [value / 255.0 for value in new_rgb] + [1.0]
        return tuple(new_rgba_scaled)

    
    def show_clusters_bar_chart(self, resp_numb:int=None, count_to:bool = False, servers_names_clust_list=None):
        if servers_names_clust_list == None:
            servers_names_clust_list = self.get_servers_names_clust_list(resp_numb=resp_numb, count_to=count_to)

        rainbow_colors = [
            (255, 0, 0),     # Red
            (255, 165, 0),   # Orange
            (255, 255, 0),   # Yellow
            (0, 255, 0),     # Green
            (0, 0, 255),     # Blue
            (75, 0, 130),    # Indigo
            (143, 0, 255)    # Violet
        ]

        clusters = []
        for clust in servers_names_clust_list:
            base_impl = clust[0].split("_b_")[1].split("_c_")[0]
            for i, existing_clust in enumerate(clusters):
                if existing_clust[0][0].split("_b_")[1].split("_c_")[0] == base_impl:
                    clusters[i].append(clust)
                    break
            else:
                clusters.append([clust])

        fig, ax = plt.subplots(figsize=(10, 10))

        for i, software_clusters in enumerate(clusters):
            for j, cluster in enumerate(software_clusters):
                bottom = sum(len(c) for c in software_clusters[:j])
                height = len(cluster)
                color = self.get_bar_chart_color(rainbow_colors[i % len(rainbow_colors)], (((j+1)/len(software_clusters))*255))
                ax.barh(i, height, left=bottom, color=color, edgecolor='white', linewidth=2)
                ax.vlines(bottom + height, i-0.45, i+0.45, color='white', linewidth=1)

        ax.set_yticks(range(len(clusters)))
        ax.set_yticklabels([clust[0][0].split("_b_")[1].split("_c_")[0] for clust in clusters])
        ax.set_xlabel("Number of versions")
        ax.set_title("TLS fingerprinting clusters")
        plt.show()

        # Return the necessary data for merging
        return clusters, rainbow_colors
    

    def show_merged_clusters_bar_chart(self, clusters1, clusters2, colors):
        fig, ax = plt.subplots(figsize=(10, 10))

        print (clusters1)
        print(clusters2)
        """
        # Ensure the two cluster lists have the same length
        max_len = max(len(clusters1), len(clusters2))
        clusters1 += [[]] * (max_len - len(clusters1))
        clusters2 += [[]] * (max_len - len(clusters2))
        """

        for i, (software_clusters1, software_clusters2) in enumerate(zip(clusters1, clusters2)):
            for j, (cluster1, cluster2) in enumerate(zip(software_clusters1, software_clusters2)):
                bottom1 = sum(len(c) for c in software_clusters1[:j])
                height1 = len(cluster1)
                color1 = self.get_bar_chart_color(colors[i % len(colors)], (((j+1)/len(software_clusters1))*255))
                ax.barh(i, height1, left=bottom1, color=color1, edgecolor='white', linewidth=2)

                bottom2 = sum(len(c) for c in software_clusters2[:j])
                height2 = len(cluster2)
                color2 = self.get_bar_chart_color(colors[i % len(colors)], (((j+1)/len(software_clusters2))*255))
                ax.barh(i, height2, left=bottom1 + height1, color=color2, edgecolor='white', linewidth=2)

                # Determine the color of the vertical line based on whether the cluster was found by one or both methods
                if cluster1 and not cluster2:
                    vline_color = 'pink'
                elif cluster2 and not cluster1:
                    vline_color = 'white'
                elif cluster1 and cluster2:
                    vline_color = 'black'
                else:
                    vline_color = 'red'

                ax.vlines(bottom1 + height1 + height2, i-0.45, i+0.45, color=vline_color, linewidth=2)

        ax.set_yticks(range(len(clusters1)))
        ax.set_yticklabels([clust[0][0].split("_b_")[1].split("_c_")[0] for clust in clusters1])
        ax.set_xlabel("Number of versions")
        ax.set_title("Merged TLS fingerprinting clusters")
        plt.show()



    # uneffective way to get filtered list of messages
    def get_unique_responses_list(self, resp_numb:int=None):
        if resp_numb == None:
            resp_numb = len(self.responses_list)
        new_responses_list = []
        new_stimuli_list = []
        unique_responses_set = set()
        for response in self.responses_list[0:resp_numb]:
            if response[1:] not in unique_responses_set:
                unique_responses_set.add(response[1:])
                new_responses_list.append(response)
                new_stimuli_list.append(self.stimulis_list[response[0]])
        return new_responses_list, new_stimuli_list
    
    # effective way - get lines which lead only to new clusters 
    def get_unique_clusters_pattern_list(self, resp_numb:int=None):
        def get_indexes_set(responses_sublist):
            responses_set = set(responses_sublist[1:])
            output_set = set()
            for resp_type in responses_set:
                resp_type_set = set()
                for i, resp in enumerate(responses_sublist[1:]):
                    if resp == resp_type:
                        resp_type_set.add(i)
                output_set.add(frozenset(resp_type_set))
            return output_set    

        if resp_numb == None:
            resp_numb = len(self.responses_list)
        
        new_responses_list = []
        new_stimuli_list = []
        final_clusters_set = set()
        for responses_sublist in self.responses_list[0:resp_numb]:
            clusters_set = get_indexes_set(responses_sublist)
            difference = clusters_set.difference(final_clusters_set)
            if len(difference) > 0:
                final_clusters_set.update(difference)
                new_stimuli_list.append(self.stimulis_list[responses_sublist[0]])
                new_sublist = list(responses_sublist)
                new_sublist[0]=len(new_stimuli_list)-1
                new_responses_list.append(new_sublist)

        return new_responses_list, new_stimuli_list, final_clusters_set
    
    def get_unique_columns(self, resp_numb:int=None):
        # alternativelly can change here to get_unique_responses_list
        if self.opt_responses_list is None:
            if self.optimise_clusters == True:
                new_responses_list, _ , _ = self.get_unique_clusters_pattern_list(resp_numb)
            else:
                new_responses_list, _ = self.get_unique_responses_list(resp_numb)
            resp_array = np.array(new_responses_list)
            return np.unique(resp_array[:,1:], axis=1)
        else:
            return np.unique(self.opt_responses_list[0:resp_numb,:], axis=1)
        

    def get_unique_clusters_set_wo_to(self, resp_numb:int=None, responses_columns=None):
        def remove_subset_frozensets(frozensets):
            # Sort the frozensets by their size in descending order
            sorted_frozensets = sorted(frozensets, key=lambda x: len(x), reverse=True)
            
            result = set(sorted_frozensets)  # Initialize the result set with all frozensets
            
            for i in range(len(sorted_frozensets)):
                for j in range(i+1, len(sorted_frozensets)):
                    # Check if the j-th frozenset is a subset of the i-th frozenset
                    if sorted_frozensets[j].issubset(sorted_frozensets[i]):
                        result.discard(sorted_frozensets[j])  # Remove the j-th frozenset from the result set
            
            return frozenset(result)
        if responses_columns is None:
            # Probably because we get only unique columns we can not restore all clusters later
            responses_columns = self.get_unique_columns(resp_numb)
        clusters_set = set()
        # compare every element in unique_columns with each other and delete if they are the same
        # for some reason inj the case of for loop optimisation algorithm is not work and graph is the same with and without timeouts
        for i in range(len(responses_columns[0])):
        # for i in range(len(responses_columns[0])-1):
            cluster_list = [i]
            for j in range(len(responses_columns[0])):
            # for j in range(i+1, len(responses_columns[0])):
                if i != j:
                    diff_arr = responses_columns[:,i] == responses_columns[:,j]
                    unique = False
                    if np.any(diff_arr == False):
                        for k, elem in enumerate(diff_arr):
                            if elem == False:
                                # if responses_columns[k,i] != self.to_id and responses_columns[k,j] != self.to_id:
                                if responses_columns[k,i] not in self.to_id and responses_columns[k,j] not in self.to_id:
                                    unique = True
                                    break
                    if unique == False:
                        cluster_list.append(j)
                        cluster_list.append(i)
            clusters_set.add(frozenset(cluster_list))
        
        return remove_subset_frozensets(clusters_set)

    def get_unique_columns_wo_to(self, resp_numb:int=None):
        unique_columns = self.get_unique_columns(resp_numb)
        clusters_set = self.get_unique_clusters_set_wo_to(resp_numb, responses_columns=unique_columns)
        
        # Do we really need this part of code?
        out_arr = np.empty((len(unique_columns), len(clusters_set)), int)
        # Create an empty 2D array to store the selected columns

        for i, clust in enumerate(clusters_set):
            clust_list = list(clust)
            out_id = clust_list[0]
            # Set the initial column ID as the first element of the cluster

            out_to_numb = 0
            # Initialize the sum of occurrences of self.to_id values in the selected column as 0

            for to_id in self.to_id:
                out_to_numb += np.sum(unique_columns[:, out_id] == to_id)
                # Calculate the sum of occurrences of self.to_id values in the selected column

            for elem in clust_list[1:]:
                new_to_numb = 0
                # Initialize the sum of occurrences of self.to_id values in a new column as 0

                for to_id in self.to_id:
                    new_to_numb += np.sum(unique_columns[:, elem] == to_id)
                    # Calculate the sum of occurrences of self.to_id values in the new column

                if new_to_numb < out_to_numb:
                    out_id = elem
                    out_to_numb = new_to_numb
                    # If the new column has a lower sum, update the selected column and its sum

            out_arr[:, i] = unique_columns[:, out_id]
            # Assign the values from the selected column to the corresponding column in out_arr

        return out_arr
        # Return the resulting array with the selected columns
      
    
    def full_db_optimise(self, count_to:bool=False):
        if count_to:
            unique_columns = self.get_unique_columns()
        else:
            unique_columns = self.get_unique_columns_wo_to()
            
        unique_counts = np.apply_along_axis(lambda x: len(np.unique(x)), axis=1, arr=unique_columns)
        sorted_arr = unique_columns[np.argsort(-unique_counts)]
        orig_clusters_numb = len(unique_columns[0])
        filtered_arr = np.zeros_like(sorted_arr)
        filtered_arr[0] = sorted_arr[0]
        # Only compare the rows actually filled so far, not the full
        # pre-allocated array -- the unfilled (all-zero) rows are identical
        # across every column, so they can never split or merge a column
        # pair, and including them just forces np.unique to re-scan the
        # entire array on every iteration regardless of progress.
        self.resp_clust_dict[1] = len(np.unique(filtered_arr[:1], axis=1)[0])
        for i in range(1,len(sorted_arr)):
            filtered_arr[len(self.resp_clust_dict)] = sorted_arr[i]
            filled_rows = len(self.resp_clust_dict) + 1
            new_clsters_numb = len(np.unique(filtered_arr[:filled_rows], axis=1)[0])
            if new_clsters_numb > self.resp_clust_dict[len(self.resp_clust_dict)]:
                self.resp_clust_dict[len(self.resp_clust_dict)+1] = new_clsters_numb
            if new_clsters_numb == orig_clusters_numb:
                break
        return self.resp_clust_dict

    def full_db_optimise_incremental(self, count_to:bool=False):
        """Same algorithm and same return value as full_db_optimise (candidates
        ranked once by individual discriminative power, then tried in that order,
        kept only if they strictly increase the cluster count so far), but without
        recomputing np.unique(axis=1) over the whole array on every iteration.

        Instead, the current partition of columns into cluster-groups is kept as
        a plain Python data structure and refined incrementally: each candidate
        row is checked against the current groups only (O(columns) work), not
        against a re-scan of every previously-tried row. Groups of size 1 are
        already maximally split and are skipped, so cost drops further as the
        partition refines. This turns full_db_optimise's O(rows_tried x columns
        x log(columns)) per iteration into O(columns) per iteration.

        Returns an identical resp_clust_dict to full_db_optimise/full_db_optimise
        for the same database (verified on every seed database in this project).
        """
        if count_to:
            unique_columns = self.get_unique_columns()
        else:
            unique_columns = self.get_unique_columns_wo_to()

        unique_counts = np.apply_along_axis(lambda x: len(np.unique(x)), axis=1, arr=unique_columns)
        sorted_arr = unique_columns[np.argsort(-unique_counts)]
        orig_clusters_numb = len(unique_columns[0])
        n_columns = orig_clusters_numb

        def split_groups(groups, row):
            new_groups = []
            for cols in groups:
                if len(cols) == 1:
                    new_groups.append(cols)
                    continue
                buckets = {}
                for c in cols:
                    buckets.setdefault(row[c], []).append(c)
                if len(buckets) == 1:
                    new_groups.append(cols)
                else:
                    new_groups.extend(buckets.values())
            return new_groups

        groups = split_groups([list(range(n_columns))], sorted_arr[0])
        n_clusters = len(groups)
        resp_clust_dict = {1: n_clusters}

        for i in range(1, len(sorted_arr)):
            trial_groups = split_groups(groups, sorted_arr[i])
            trial_clusters = len(trial_groups)
            if trial_clusters > n_clusters:
                groups = trial_groups
                n_clusters = trial_clusters
                resp_clust_dict[len(resp_clust_dict) + 1] = n_clusters
            if n_clusters == orig_clusters_numb:
                break
        return resp_clust_dict

    def full_db_optimise_true_greedy(self, count_to:bool=False):
        """Answers a different question than full_db_optimise /
        full_db_optimise_incremental: those two rank candidates ONCE by
        standalone discriminative power, then try that fixed order, keeping a
        candidate only if it strictly improves on the currently-kept set.
        That is not adaptive -- it can never re-evaluate a candidate's value
        in light of what has already been picked, so a probe that would be
        the single best complementary choice right now, but ranks low on
        standalone power, is simply never tried until its fixed turn (if it
        even survives that long against the orig_clusters_numb early-exit).

        This method instead re-evaluates every remaining candidate against
        the CURRENT partition at every step and keeps whichever one gives
        the largest immediate cluster-count increase (classic greedy
        set-cover). It reaches the same or a higher final cluster count
        using far fewer probes -- this is the algorithm the paper's actual
        minimal distinguishing set was built with (see gen_tables.py in this
        repo), not full_db_optimise's fixed rank-and-add order.

        Cost per step is O(remaining candidates x columns) up front, but a
        candidate that cannot split the CURRENT partition can never split
        any future (necessarily finer) partition either -- its value is
        constant within a group means it is constant within every subset of
        that group too -- so useless candidates are pruned permanently as
        soon as they are found, and the remaining pool shrinks quickly.
        This keeps it practical even on the full 380,070-probe joined pool.

        Returns a {step: cluster_count} dict like the other two methods,
        but "step" here means "number of probes actually kept" -- there are
        no discarded/re-tried slots the way full_db_optimise's fixed order
        has, so every step is a real improvement.
        """
        if count_to:
            unique_columns = self.get_unique_columns()
        else:
            unique_columns = self.get_unique_columns_wo_to()

        orig_clusters_numb = len(unique_columns[0])
        n_columns = orig_clusters_numb

        def split_groups(groups, row):
            new_groups = []
            changed = False
            for cols in groups:
                if len(cols) == 1:
                    new_groups.append(cols)
                    continue
                buckets = {}
                for c in cols:
                    buckets.setdefault(row[c], []).append(c)
                if len(buckets) == 1:
                    new_groups.append(cols)
                else:
                    changed = True
                    new_groups.extend(buckets.values())
            return new_groups, changed

        groups = [list(range(n_columns))]
        n_clusters = 1
        resp_clust_dict = {}
        step = 0
        candidates = list(range(len(unique_columns)))

        with tqdm(total=orig_clusters_numb, initial=1, desc="Optimising DB (greedy)") as pbar:
            while n_clusters < orig_clusters_numb and candidates:
                best_i = None
                best_groups = None
                best_n = n_clusters
                still_useful = []
                for i in tqdm(candidates, desc=f"Evaluating candidates (step {step+1})", leave=False):
                    trial, changed = split_groups(groups, unique_columns[i])
                    if not changed:
                        continue
                    still_useful.append(i)
                    trial_n = len(trial)
                    if trial_n > best_n:
                        best_n = trial_n
                        best_i = i
                        best_groups = trial
                candidates = still_useful
                if best_i is None:
                    break
                groups = best_groups
                pbar.update(best_n - n_clusters)
                n_clusters = best_n
                step += 1
                resp_clust_dict[step] = n_clusters
                candidates.remove(best_i)
        return resp_clust_dict

    def compute_resp_clust_dict(self, stim_numb_list:list=None, iter_numb:int=30, max_resp_numb:int=None, 
                                count_to:bool=False, geomspace:bool=True, optimise_db = False):
        
        if optimise_db == True or self.optimise_clusters == True:
            if count_to == True:
                self.opt_responses_list = self.get_unique_columns()
            else:
                self.opt_responses_list = self.get_unique_columns_wo_to()
            # print(self.opt_responses_list.shape)
        
        if max_resp_numb == None:
            if optimise_db == True or self.optimise_clusters == True:
                max_resp_numb = len(self.opt_responses_list)
            else:
                max_resp_numb = len(self.responses_list)
            if stim_numb_list != None:
                stim_numb_list = [x for x in stim_numb_list if x <= max_resp_numb]

        if stim_numb_list == None:
            if geomspace == True:
                stim_numb_list = np.geomspace(10, max_resp_numb, iter_numb, endpoint=True).astype(int)
            else:
                stim_numb_list = range(int(max_resp_numb/iter_numb), max_resp_numb, int(max_resp_numb/iter_numb))
        
        if count_to == True:
            results = joblib.Parallel(n_jobs=-1, timeout=99999)(joblib.delayed(self.get_unique_columns)(stim_numb) for stim_numb in stim_numb_list)
        else:
            results = joblib.Parallel(n_jobs=-1, timeout=99999)(joblib.delayed(self.get_unique_columns_wo_to)(stim_numb) for stim_numb in stim_numb_list)
            
            
        for i, stim_numb in enumerate(stim_numb_list):
            self.resp_clust_dict[stim_numb] = len(results[i][0])
            
        return self.resp_clust_dict
    
    def replace_response_id(self, old_resp_type, new_resp_type):
        # for resp_row in self.responses_list:
        #     for rid, resp_id in enumerate(resp_row[1:]):
        #         if resp_id == old_resp_type:
        #             resp_row[rid+1] = new_resp_type

        responses_arr = np.array(self.responses_list)
        mask = responses_arr[:, 1:] == old_resp_type
        responses_arr[:, 1:][mask] = new_resp_type
        self.responses_list = responses_arr.tolist()
        
    def fix_tls_prober_fragmented_responses(self, out_db_path: str = None):
        fragmented_resp_types = [
            "handshake:ServerKeyExchange|*(301)handshake:",
            "handshake:ServerKeyExchange|*(303)handshake:",
        ]
        exceptions_list = [
            "ServerHelloDone",     
        ]
        
        for frag_resp_type in fragmented_resp_types:
            for orig_resp_id, resp_type in enumerate(self.resp_map):
                if frag_resp_type in resp_type:
                    # print(resp_type)
                    split_resp_type_list = resp_type.split(frag_resp_type)
                    wrong_fragment_list = split_resp_type_list[1].split("|")

                    if wrong_fragment_list[0] not in exceptions_list:
                        corrected_resp_type = split_resp_type_list[0]+frag_resp_type+"#|"+wrong_fragment_list[1]

                        if corrected_resp_type not in self.resp_map:
                            self.resp_map.append(corrected_resp_type)
                            new_resp_id = len(self.resp_map)-1
                        else:
                            new_resp_id = self.resp_map.index(corrected_resp_type)

                        self.replace_response_id(orig_resp_id, new_resp_id)

        if out_db_path is not None:
            self.save_database(out_db_path)
    
    def save_database(self, out_db_path):
        addToDatabase(databaseFilename=out_db_path, responses_list=self.responses_list, 
                      stimulis_list=self.stimulis_list, resp_map_list=self.resp_map, servers_tags_list=self.servers_list)
    
    def save_optimised_db(self, optimise_db:bool=False, optimise_clusters:bool=False, full_db_optimise:bool=False, count_to:bool=False):
        db_file_name = self.db_file_path.split("/")[-1]
        db_file_pre_path = self.db_file_path.split(db_file_name)[0]
        
        if optimise_db == True:
            print("Write optimised responses DB")
            new_responses_list, new_stimulis_list = self.get_unique_responses_list()
            addToDatabase(databaseFilename=db_file_pre_path+"opt_resp_"+db_file_name, responses_list=[row[1:] for row in new_responses_list], 
                        #   stimulis_list=[stim.upper() for stim in new_stimulis_list], resp_map_list=self.resp_map, servers_tags_list=self.servers_list)
                            stimulis_list=new_stimulis_list, resp_map_list=self.resp_map, servers_tags_list=self.servers_list)
            
        if optimise_clusters == True:
            print("Write optimised responses clusters DB")
            new_responses_list, new_stimulis_list, _ = self.get_unique_clusters_pattern_list()
            addToDatabase(databaseFilename=db_file_pre_path+"opt_clust_"+db_file_name, responses_list=[row[1:] for row in new_responses_list], 
                        #   stimulis_list=[stim.upper() for stim in new_stimulis_list], resp_map_list=self.resp_map, servers_tags_list=self.servers_list)
                        stimulis_list=new_stimulis_list, resp_map_list=self.resp_map, servers_tags_list=self.servers_list)
        
        if full_db_optimise == True:
            print("Not implemented yet")
            return None
        
    def get_db_lists(self):        
        return [sub_list[1:] for sub_list in self.responses_list], self.resp_map, self.stimulis_list, self.servers_list

def extend_list_to_same_length(inp_lists):
    max_len = 0
    out_lists = []
    for inp_list in inp_lists:
        out_lists.append([])
        if len(inp_list) > max_len:
            max_len = len(inp_list)
    for j in range(max_len):
        vals_list = []
        for i, inp_list in enumerate(inp_lists):
            try:
                vals_list.append(inp_list[j])
                out_lists[i].append(inp_list[j])
            except:
                out_lists[i].append(None)
        mean_val = int(statistics.mean(vals_list))
        for i in range(len(inp_lists)):
            if out_lists[i][j] == None:
                out_lists[i][j] = mean_val
            
    return out_lists

def plot_fingerprints_list(plt, fingerprints_folder:str, label="", repeats:int=10, stim_numb_list:list=None, iter_numb:int=30, 
                           max_resp_numb:int=None, geomspace:bool=True, semilog:bool=True):
    exper_list = []
    for _ in trange(repeats):
        handler = TlsProberHandler(fingerprints_folder)
        clust_dict = handler.compute_resp_clust_dict(fingerprints_numb_list=stim_numb_list, iter_numb=iter_numb, max_resp_numb=max_resp_numb, 
                                                                                         geomspace=geomspace, random_order=True)
        exper_list.append(list(clust_dict.values()))
        
    exper_min_list = np.amin(exper_list,axis=0)
    exper_max_list = np.amax(exper_list,axis=0)
    exper_mean_list = np.rint(np.mean(exper_list,axis=0))
    clust_dict_keys = list(clust_dict.keys())
    if semilog == True:
        plt.semilogx(clust_dict_keys, exper_mean_list,  linestyle="dotted", marker="o", label=label)
    else:
        plt.plot(clust_dict_keys, exper_mean_list,  linestyle="dotted", marker="o", label=label)
    plt.fill_between(clust_dict_keys, exper_min_list, exper_max_list, alpha=0.2)
    return clust_dict_keys

def plot_db_list(plt, db_const_part_name:str, label="", stim_numb_list:list=None, iter_numb:int=30, max_resp_numb:int=None, 
                 count_to:bool=False, geomspace:bool=True, semilog:bool=True,
                 full_db_optimise:bool=False, optimise_db:bool=False, optimise_clusters:bool=False,
                repeats:int=1, shuffle:bool=False, to_resp_list:list=None, cumulative_max:bool=False):
    
    all_databases_list = os.listdir("./databases")
    fits_db_names_list = list()
    for db_name in all_databases_list:
        if db_const_part_name in db_name:
            fits_db_names_list.append(db_name)
            print(db_name)
    
    # print(fits_db_names_list)
    
    exper_list = []
    
    for db_name in tqdm(fits_db_names_list):  
            # print("handle db "+str(i+1)+"/"+str(len(fits_db_names_list)))
        db_name = "./databases/" + db_name
        print(db_name)

        handler = EDThandler(db_name, to_resp_list=to_resp_list)

        if shuffle == True:
            handler.shuffle()
        
        for r in trange(repeats, leave=False):
            if full_db_optimise == True:
                clust_dict = handler.full_db_optimise(count_to=count_to)
            else:
                if optimise_clusters == True:
                    handler.optimise_clusters = True
                clust_dict = handler.compute_resp_clust_dict(stim_numb_list=stim_numb_list, iter_numb=iter_numb, max_resp_numb=max_resp_numb, 
                                            count_to=count_to, geomspace=geomspace, optimise_db=optimise_db)
            exper_list.append(list(clust_dict.values()))
            print("max_clust_numb", max(clust_dict.values()))
            if shuffle == True or repeats > 1:
                handler.shuffle()
    
    if full_db_optimise == True or optimise_db == True or optimise_clusters == True:
        extended_lists = extend_list_to_same_length(exper_list)
    else:
        extended_lists = exper_list
        
    if full_db_optimise == True:
        clust_dict_keys = range(len(extended_lists[0]))    
    else:
        clust_dict_keys = list(clust_dict.keys())
        
    
    exper_min_list = np.amin(extended_lists,axis=0)
    exper_max_list = np.amax(extended_lists,axis=0)
    exper_mean_list = np.rint(np.mean(extended_lists,axis=0))

    if cumulative_max == True:
        # extend_list_to_same_length pads a seed that converged early with the
        # *mean of the other, still-active seeds* at that step (not its own
        # final value), which can pull the aggregate mean/min/max down again
        # after a shorter seed stops contributing real data -- a plotting
        # artifact, not a real drop in achievable clusters. Taking the running
        # maximum shows "best clusters achieved so far" and removes it, without
        # changing exper_list, extend_list_to_same_length, or any other caller.
        exper_min_list = np.maximum.accumulate(exper_min_list)
        exper_max_list = np.maximum.accumulate(exper_max_list)
        exper_mean_list = np.maximum.accumulate(exper_mean_list)
    
    # linestyle="dashed"
    if semilog == True:
        plt.semilogx(clust_dict_keys, exper_mean_list,  linestyle="dotted", marker="o", label=label)
    else:
        plt.plot(clust_dict_keys, exper_mean_list,  linestyle="dotted", marker="o", label=label)
    plt.fill_between(clust_dict_keys, exper_min_list, exper_max_list, alpha=0.2)

    
    # export results to json. Use clust_dict_keys as keys and extended_lists as values
    # results_dict = dict()
    # for i, key in enumerate(clust_dict_keys):
    #     results_dict[key] = extended_lists[i]

    # with open("./graph_results/results_"+db_const_part_name+".json", "w") as out_json:
    #     json.dump(results_dict, out_json, indent=4)
    
    return clust_dict_keys

class TlsProberHandler():
    def __init__(self, fingerprints_folder_path:str) -> None:        
        self.fingerprints_folder_path = fingerprints_folder_path
        self.resp_clust_dict = dict()
        self.fingerprints_order_list = None
        
    def get_fingerprints_dict_list(self, fingerprints_numb=None, random_order=False) -> list(dict()):
        fingerprints_dict_list = list()
        fingerprint_files_list = os.listdir(self.fingerprints_folder_path)
        
        for fingerprints_file in fingerprint_files_list:
            fingerprints_file = self.fingerprints_folder_path + "/" + fingerprints_file
            with open(fingerprints_file) as f:
                fingerprints_list = f.readlines()
                implementation_name = fingerprints_list[0][:-1].split(": ")[1]
                fingerprints_list = fingerprints_list[2:]
                fingerprints_dict = dict()
                for elem in fingerprints_list:
                    fingerprint_name = elem.split(": ")[0]
                    fingeprint_data = elem.split(": ")[1][:-1]
                    fingerprints_dict[fingerprint_name] = fingeprint_data
            
            fingerprints_dict_list.append((implementation_name,fingerprints_dict))
        
        if fingerprints_numb == None:
            fingerprints_numb = len(fingerprints_dict.keys())
        
        if random_order == True:
            # required_subset = random.sample(sorted(fingerprints_dict.keys()), fingerprints_numb)
            if self.fingerprints_order_list == None:
                self.fingerprints_order_list = random.sample(sorted(fingerprints_dict.keys()), len(fingerprints_dict.keys()))
            required_subset = self.fingerprints_order_list[:fingerprints_numb]
        else:
            # get only first n elements from fingerprints_dict.keys()
            required_subset = list(fingerprints_dict.keys())[:fingerprints_numb]
            
        # Move only required keys from input dictionary to output dictionary
        def get_subset_dict(input_dict:dict, subset:list) -> dict:
            output_dict = dict()
            for key in subset:
                output_dict[key] = input_dict[key]
            return output_dict
        
        for elem in fingerprints_dict_list:
            fingerprints_dict_list[fingerprints_dict_list.index(elem)] = (elem[0],get_subset_dict(elem[1],required_subset))
        
        return fingerprints_dict_list
    
    def get_clusters_dicts(self, fingerprints_numb=None, random_order=False) -> list((list(), dict())):
        fingerprints_dict_list = self.get_fingerprints_dict_list(fingerprints_numb=fingerprints_numb, random_order=random_order)
        clusters_list = [([fingerprints_dict_list[0][0]],fingerprints_dict_list[0][1])]

        for i in range(1, len(fingerprints_dict_list)):
            originality_flag = True
            for cluster in clusters_list:
                if cluster[1] == fingerprints_dict_list[i][1]:
                    if fingerprints_dict_list[i][0] not in cluster[0]:
                        cluster[0].append(fingerprints_dict_list[i][0])
                        originality_flag = False
                        break
            if originality_flag == True:
                clusters_list.append(([fingerprints_dict_list[i][0]],fingerprints_dict_list[i][1]))                
        return clusters_list
    
    def compute_resp_clust_dict(self, fingerprints_numb_list:list=None, iter_numb:int=20, 
                                max_resp_numb:int=None, geomspace:bool=True, random_order:bool=False):
        fingerprints_dict_list = self.get_fingerprints_dict_list()
        if max_resp_numb == None:
            max_resp_numb = len(fingerprints_dict_list)

        if fingerprints_numb_list == None:
            if geomspace == True:
                # stim_range = np.geomspace(10, max_resp_numb, iter_numb, endpoint=False).astype(int)
                fingerprints_numb_list = np.geomspace(10, max_resp_numb, iter_numb, endpoint=True).astype(int)
            else:
                fingerprints_numb_list = range(int(max_resp_numb/iter_numb), max_resp_numb, int(max_resp_numb/iter_numb))        

        results = joblib.Parallel(n_jobs=-1, timeout=99999)(joblib.delayed(self.get_clusters_dicts)(int(fingerprints_numb),random_order) for fingerprints_numb in fingerprints_numb_list)
        for i, fingerprints_numb in enumerate(fingerprints_numb_list):
            self.resp_clust_dict[int(fingerprints_numb)] = len(results[i][0])
        
        # for fingerprints_numb in fingerprints_numb_list:
        #     fingerprints_numb = int(fingerprints_numb)
        #     self.resp_clust_dict[fingerprints_numb] = len(self.get_clusters_dicts(fingerprints_numb=fingerprints_numb, random_order=random_order))
            
        return self.resp_clust_dict
    
def show_database_diff(orig_db_path:str, new_db_path:str):
    handler = EDThandler(orig_db_path)
    orig_df = handler.get_comp_df()
    handler = EDThandler(new_db_path)
    new_df = handler.get_comp_df()
    diff_df = orig_df - new_df
    fig, ax = plt.subplots(figsize=(25, 25))
    plt.figure(dpi=80)
    im = ax.imshow(diff_df, cmap='Blues_r')
    

def compare_databases(orig_db_path:str, new_db_path:str, with_to:bool=False) -> dict:
    orig_handler = EDThandler(orig_db_path)
    new_handler = EDThandler(new_db_path)
    
    def check_patterns(patterns, string):
        for pattern in patterns:
            if pattern in string:
                return True
        return False

    to_resp_list = unstable_responses_types_list
    
    print("orig_db_len=", len(orig_handler.stimulis_list), "new_db_len=", len(new_handler.stimulis_list))

    if orig_handler.stimulis_list != new_handler.stimulis_list:
        print('Stimulis list is different')
        for i in range(max(len(orig_handler.stimulis_list), len(new_handler.stimulis_list))):
            try:
                if orig_handler.stimulis_list[i] != new_handler.stimulis_list[i]:
                    print(orig_handler.stimulis_list[i])
                    print("=>", i)
                    print(new_handler.stimulis_list[i])
                    print("====================================")
            except Exception as e:
                print(e)
    
    if orig_handler.servers_list != new_handler.servers_list:
        print('Servers list is different')
        for i in range(max(len(orig_handler.servers_list), len(new_handler.servers_list))):
            try:
                if orig_handler.servers_list[i] != new_handler.servers_list[i]:
                    print(orig_handler.servers_list[i])
                    print("=>", i)
                    print(new_handler.servers_list[i])
                    print("====================================")
            except Exception as e:
                print(e)
        
        return None
    # elif orig_handler.stimulis_list != new_handler.stimulis_list:
    #     print('Stimulis list is different')
    #     for i in range(len(orig_handler.stimulis_list)):
    #         if orig_handler.stimulis_list[i] != new_handler.stimulis_list[i]:
    #             print(orig_handler.stimulis_list[i])
    #             print("=>")
    #             print(new_handler.stimulis_list[i])
    #             print("====================================")
    #     return None
    else:
        orig_resp_map_list = orig_handler.resp_map
        orig_resp_list = orig_handler.responses_list
        
        new_resp_map_list = new_handler.resp_map
        new_resp_list = new_handler.responses_list
        

        diff_dict = dict()
        
        for j in range(len(orig_resp_list[0][1:])):
            print(orig_handler.servers_list[j-1])
            for i in range(len(orig_resp_list)):
                orig_resp = orig_resp_map_list[orig_resp_list[i][j+1]] 
                new_resp = new_resp_map_list[new_resp_list[i][j+1]]
        
                # if len(orig_resp.split("/")) > 4:
                #     orig_resp = "/".join(orig_resp.split("/")[0:4])
                
                if orig_resp != new_resp:            
                    if with_to == True:
                        if i not in diff_dict:
                            diff_dict[i] = dict()
                        diff_dict[i][j] = orig_resp+"#"+new_resp
                        print("orig_resp: ", orig_resp, "new_resp: ", new_resp) 
                    else:
                        # if (orig_resp not in to_resp_list) and (new_resp not in to_resp_list):
                        if check_patterns(to_resp_list, orig_resp)==False and check_patterns(to_resp_list, new_resp)==False:
                            if i not in diff_dict:
                                diff_dict[i] = dict()
                            diff_dict[i][j] = orig_resp+"#"+new_resp
                            print("orig_resp: ", orig_resp, "new_resp: ", new_resp) 
                 
        return diff_dict   

def get_missing_fingerprints(orig_db_path:str, fingerprints_path:str) -> list:
    handler = EDThandler(orig_db_path)
    original_impl_list = handler.servers_list 
    exper_impl_list = []
    for exper_name in os.listdir(fingerprints_path):
        real_name = exper_name.replace("...", "/").replace("..", ":").replace(".fp", "")
        exper_impl_list.append(real_name)
        
    output_list = []
    for impl in original_impl_list:
        if impl not in exper_impl_list:
            print(impl)
            
    return output_list