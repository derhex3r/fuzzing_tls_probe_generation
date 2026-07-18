#!/usr/bin/python

import os
from platform import release
import sys
import sqlite3
import datetime
import pandas as pd

impl_tags_file_name = "auto_impl_tags.csv"

familyMap = {
    'openssl':      'OpenSSL',
    'boringssl':    'BoringSSL',
    'libressl':     'LibreSSL',
    'nss':          'NSS',
    'bearssl':      'BearSSL',
    'matrixssl':    'MatrixSSL',
    'mbedtls':      'mbedTLS',
    'wolfssl':      'wolfSSL',
    'fleatls':      'fleaTLS',
    'google':       'Google',
}


#
# _____________________________________________________________________________
#
def usage():

    print('Usage: ./to-sqlite.py [OPTIONS]')
    print('\nOptions:')
    print('  -d<database-file>      select the database file')
    print('  -s<stimuli-file>       the stimuli file to write to database')
    print('  -r<response-file>      the response file to write to database')
    print('  -l<server-list-file>   the server list file to write to database')


#
# _____________________________________________________________________________
#
def main(argv):

    if len(argv) < 1:
        usage()
        return

    # Parsing command line arguments
    args = {
        'd': None,  # The database filename
        's': None,  # The stimuli file 
        'r': None,  # The response file
        'l': None,  # The server list file
        'i': None,  # Info to write
    }
    argFileIndex = None
    for i, arg in enumerate(argv):
        if not arg.startswith('-'):
            argFileIndex = i
            break
        if len(arg) < 2:
            continue   
        if len(arg) < 3:
            # >>> Boolean flag >>>
            args[arg[1]] = True
            continue
        if arg[1] in '':
            # >>> Integer argument >>>
            args[arg[1]] = int(arg[2:])
        elif arg[1] in '':
            # >>> Float argument >>>
            args[arg[1]] = float(arg[2:])
        else:
            # >>> String argument >>>
            args[arg[1]] = arg[2:]

    databaseFilename = args['d']
    stimuliFilename = args['s']
    dotResponsesFilename = args['r']
    serverListFilename = args['l']
    infoStr = args['i']

    if not databaseFilename:
        print('Missing database file. Stopping.')
        return 
    
    addToDatabaseFromFiles(databaseFilename, stimuliFilename, dotResponsesFilename, serverListFilename, infoStr)
    

def addToDatabaseFromFiles(databaseFilename, stimuliFilename, dotResponsesFilename, serverListFilename, infoStr):
    # Open data base
    conn = sqlite3.connect(databaseFilename)
    sqliteCursor = conn.cursor()

    if infoStr:
        info = {}
        for token in infoStr.split(','):
            subtokens = token.split('=')            
            if len(subtokens) != 2:
                continue
            info[subtokens[0]] = subtokens[1]

        print('Info ({}) --> {}'.format(', '.join(['{} = {}'.format(k, v) \
                for k, v in info.iteritems()]), databaseFilename))

        writeInfo(sqliteCursor, info)

    if stimuliFilename:
        print('Stimuli ({}) --> {}'.format(stimuliFilename, databaseFilename))

        tStart = datetime.datetime.now()
        n = writeStimuliFromFile(sqliteCursor, stimuli_filename=stimuliFilename)
        tEnd = datetime.datetime.now()

        print('Writing stimuli: {:.1f} ops/s'. \
                format(float(n) / (tEnd - tStart).total_seconds()))

    if dotResponsesFilename:
        print('Responses ({}) --> {}'.format(stimuliFilename, databaseFilename))

        tStart = datetime.datetime.now()
        n = writeResponsesFromFile(sqliteCursor, dotResponsesFilename=dotResponsesFilename)
        tEnd = datetime.datetime.now()

        print('Writing responses: {:.1f} ops/s'. \
                format(float(n) / (tEnd - tStart).total_seconds()))

    if serverListFilename:
        print('Server list ({}) --> {}'.format(serverListFilename, databaseFilename))

        n = writeServerListFromFile(sqliteCursor, serverListFilename)

        print('Writing server list: {} servers'.format(n))


    # Save (commit) the changes
    conn.commit()

    # We can also close the connection if we are done with it.
    # Just be sure any changes have been committed or they will be lost.
    conn.close()

def addToDatabase(databaseFilename:str, responses_list:list, resp_map_list:list, stimulis_list:list, servers_tags_list:list, infoStr:str=None):
    # Open data base
    print('Opening database: {}'.format(databaseFilename))
    conn = sqlite3.connect(databaseFilename)
    sqliteCursor = conn.cursor()

    if infoStr:
        info = {}
        for token in infoStr.split(','):
            subtokens = token.split('=')            
            if len(subtokens) != 2:
                continue
            info[subtokens[0]] = subtokens[1]

        print('Info ({}) --> {}'.format(', '.join(['{} = {}'.format(k, v) \
                for k, v in info.iteritems()]), databaseFilename))

        writeInfo(sqliteCursor, info)
    
    result = writeServerList(sqliteCursor, servers_tags_list)
    
    if result!= None:
        print('Writing server list: {} servers'.format(result))
        writeResponses(sqliteCursor, responses_list, resp_map_list)
        writeStimuli(sqliteCursor, stimulis_list)
        
        
        # Save (commit) the changes
        conn.commit()
        # We can also close the connection if we are done with it.
        # Just be sure any changes have been committed or they will be lost.
        conn.close()


#
# _____________________________________________________________________________
#
def writeInfo(sqliteCursor, info):

    # Create info table
    sql = 'CREATE TABLE IF NOT EXISTS info (key TEXT, value TEXT)'
    sqliteCursor.execute(sql)

    # Fill info table
    sql = 'INSERT INTO info VALUES (?, ?)'
    for key in info:
        values = (
                key,
                info[key],
        )
        sqliteCursor.execute(sql, values)


#
# _____________________________________________________________________________
#
#
# _____________________________________________________________________________
#
def writeResponsesFromFile(sqliteCursor, dotResponsesFilename:str=None):
    # Read responses from file
    # why used special variable for dim? could it lust be caounter as len(responses)?
    # responses, dim, responseMap = read_responses_from_file(responses_file)
    # responses.shape = (50000, 253) where response is ID in int form
    # responsesMap example {'0/d': 4, '0/AL/50/Rv0301': 5,}
    responses, inv_resp_map = read_dot_responses_from_file(dotResponsesFilename)
    n = writeResponses(sqliteCursor=sqliteCursor, responses_list=responses, resp_map_list=inv_resp_map, is_resp_reversed=True)
    return n

def get_key_by_value(dictionary, value):
    for key in dictionary:
        if dictionary[key] == value:
            return key
    return None

def writeResponses(sqliteCursor, responses_list: list = None, resp_map_list: list = None, is_resp_reversed: bool = False):
    # Check if the resp_map table exists in the database
    cursor = sqliteCursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='resp_map'")
    resp_map_exists = cursor.fetchone() is not None

    if is_resp_reversed == False:
        inv_resp_map = {v: id for id, v in enumerate(resp_map_list)}
    else:
        inv_resp_map = resp_map_list

    # If resp_map table exists, retrieve existing values
    existing_resp_map = {}
    if resp_map_exists:
        sql = 'SELECT * FROM resp_map'
        cursor = sqliteCursor.execute(sql)
        for row in cursor:
            existing_resp_map[row[1]] = row[0]
        
        sql = "SELECT COUNT(*) FROM responses"
        last_resp_id = sqliteCursor.execute(sql).fetchone()[0]
        
    # Create response map table
    sql = 'CREATE TABLE IF NOT EXISTS resp_map (resp_id INTEGER PRIMARY KEY, resp_rmax TEXT)'
    sqliteCursor.execute(sql)

    # Fill response map table with new values
    new_resp_map = {}
    for response_str in inv_resp_map:
        if response_str not in existing_resp_map.keys():
            new_resp_map[response_str] = len(existing_resp_map) + len(new_resp_map)
            values = (
                new_resp_map[response_str],
                response_str,
            )
            sqliteCursor.execute('INSERT INTO resp_map VALUES (?, ?)', values)
    
    response_map = {**existing_resp_map, **new_resp_map}
    
    # import json
    
    # with open("existing_resp_map.json", "w") as out_file:
    #     json.dump(existing_resp_map, out_file, indent=4)
        
    # with open("new_resp_map.json", "w") as out_file:
    #     json.dump(new_resp_map, out_file, indent=4)
        
    # with open("resp_map.json", "w") as out_file:
    #     json.dump(response_map, out_file, indent=4)
    
    # Create response table
    dim = len(responses_list[0])
    sql = "CREATE TABLE IF NOT EXISTS responses (stim_id INTEGER PRIMARY KEY, {})".format(
        ', '.join(['r{} INT'.format(i) for i in range(dim)]))
    sqliteCursor.execute(sql)

    # Write response table
    n = 0
    
    sql = 'INSERT INTO responses VALUES (?, {})'.format(', '.join(['?']*dim))
    for stimulus_id, response in enumerate(responses_list):
        if resp_map_exists:
            resp_str_list = [get_key_by_value(inv_resp_map, r) for r in response]
            # print("len resp_str_list:", len(resp_str_list))
            # print("len resp_str_list[0]:", len(resp_str_list[0]))
            response = [response_map[r] for r in resp_str_list]
            # for n, r in enumerate(resp_str_list):
            #     try:
            #         test = response_map[r]
            #     except Exception as exc:
            #         print("An error:", exc)
            #         # print("res:", r)
            #         # print("resp_str_list:", resp_str_list[0:2])
            #         # print("response_map:", response_map)

            #         print("numb:", n, "r:", r)

                
            sqliteCursor.execute(sql, (stimulus_id+last_resp_id,) + tuple(response))
        else:
            sqliteCursor.execute(sql, (stimulus_id,) + tuple(response))
        n += 1
        if (n % 10000) == 0:
            print(n)
    return n


#
# _____________________________________________________________________________
#
def writeStimuliFromFile(sqliteCursor,  stimuli_filename:str=None):
    # Read stimuli from file
    stimuli, parameters = read_stimuli_from_file(stimuli_filename)
    n = writeStimuli(sqliteCursor, stimuli_list=stimuli, parameters=parameters)
    
    return n
    
def writeStimuli(sqliteCursor, stimuli_list: list = None, parameters: list = None):
    if parameters is None:
        parameters = [{}] * len(stimuli_list)

    # Check if stimuli table already exists
    cursor = sqliteCursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='stimuli'")
    table_exists = cursor.fetchone() is not None

    # If stimuli table doesn't exist, create it
    if not table_exists:
        sql_create_table = "CREATE TABLE stimuli (stim_id INT NOT NULL, parent_stim_id INT, " + \
                           "level INT, n_dropped_duplicates INT, stimulus BLOB NOT NULL)"
        sqliteCursor.execute(sql_create_table)
        start_id = 0
    else:
        # Get the largest existing stim_id and start appending from there
        cursor = sqliteCursor.execute("SELECT MAX(stim_id) FROM stimuli")
        start_id = cursor.fetchone()[0] + 1

    # Write stimuli to table
    n = start_id
    for stimulus, pars in zip(stimuli_list, parameters):
        sql_insert = "INSERT INTO stimuli VALUES (?, ?, ?, ?, ?)"

        par_ID = int(pars["ID"].strip("#")) if "ID" in pars else None
        par_PID = pars["PID"].strip("#") if "PID" in pars else None
        if par_PID == "*":
            par_PID = None
        else:
            try:
                par_PID = int(par_PID)
            except Exception:
                par_PID = None

        par_level = pars.get("level", None)
        par_DD = pars.get("DD", None)

        if par_ID is not None and par_ID != n:
            print("Stimuli ID ({}) does not match its position in stimuli file ({}).".format(par_ID, n))

        # values = (n, par_PID, par_level, par_DD, sqlite3.Binary(stimulus.decode('hex')))
        values = (n, par_PID, par_level, par_DD, sqlite3.Binary(bytearray.fromhex(stimulus)))
        sqliteCursor.execute(sql_insert, values)
        n += 1
        if (n % 10000) == 0:
            print(n)

    return n

#
# _____________________________________________________________________________
#
def writeServerListFromFile(sqliteCursor, filename):
    # Read server list from file
    servers_tags_list = readServerList(filename)
    n = writeServerList(sqliteCursor, servers_tags_list)
    return n
    
def writeServerList(sqliteCursor, servers_tags_list:list=None):
    # Check if servers table exists
    sqlCheckTable = "SELECT name FROM sqlite_master WHERE type='table' AND name='servers'"
    sqliteCursor.execute(sqlCheckTable)
    res = sqliteCursor.fetchone()
    if res:
        # Check if servers_tags_list is different from servers table
        sqlSelectAll = "SELECT srv_tag FROM servers"
        sqliteCursor.execute(sqlSelectAll)
        existing_servers_tags = [r[0] for r in sqliteCursor.fetchall()]
        if servers_tags_list == existing_servers_tags:
            return len(servers_tags_list)
        else:
            print("Server list in database is different from server list in file. Aborting.")
            for i in range(len(servers_tags_list)):
                if servers_tags_list[i] != existing_servers_tags[i]:
                    print("In line", i)
                    print("Ex:", existing_servers_tags[i])
                    print("New:", servers_tags_list[i])
            return None
    else:
        # Create server list table
        sqlCreateTable = "CREATE TABLE servers (srv_id INT NOT NULL, target TEXT, builder_img TEXT, base_img TEXT, srv_family TEXT, srv_version TEXT, srv_release_date TEXT, supported_tls TEXT, srv_tag TEXT NOT NULL)"
        sqliteCursor.execute(sqlCreateTable)

        # Write server list table
        for i, full_tag in enumerate(servers_tags_list):
            target_part = full_tag.split("_b_")[0].split("/")[-1]
            tls_impl_name = full_tag.split("_c_")[0].split("_b_")[1]
            tag_part = full_tag.split(":")[0].split("_c_")[-1]
            version_part = full_tag.split(":")[-1].split("_n")[0]

            tag_part_str = tag_part.replace("_t_", ":").replace("_i_", "/")

            builder_img_part = tag_part_str.split("_")[0]
            base_img_part = tag_part_str.split("_")[1]

            family = tls_impl_name

            project_path = os.path.abspath("../")
            tags_data_file = project_path+"/base_implementations/"+tls_impl_name+"/"+impl_tags_file_name
            try:
                tags_data_df = pd.read_csv(tags_data_file)
                release_date = tags_data_df.loc[tags_data_df.version == version_part]['release_date'].values[0]
                supported_tls_versions = tags_data_df.loc[tags_data_df.version == version_part]['supported_tls'].values[0]
            except:
                # TODO implement different repository for this files
                release_date = None
                supported_tls_versions = None

            values = (i, target_part, builder_img_part, base_img_part, family, version_part, release_date, supported_tls_versions, full_tag)
            sqlInsert = "INSERT INTO servers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            sqliteCursor.execute(sqlInsert, values)

        return len(servers_tags_list)

#
# _____________________________________________________________________________
#
def read_dot_responses_from_file(dot_responses_file, **kwargs):
    responseMap = {}
    
    # The implementation filter
    implFilter = kwargs.get('implFilter', None)

    # To store the resonses read from file
    responses = []

    # Dimensionality (number of servers)
    dim = None

    stimulus_id_offset = None

    iLine = 0
    for line in open(dot_responses_file):
        iLine += 1

        # Split line into its components
        tokens = line.split(':')
        stimulus_ref = tokens[0]
        stimulus_id = int(stimulus_ref[1+stimulus_ref.find('#'):])
        response_signature = tokens[1]
        #mypars = tokens[2] if len(tokens) > 2 else None

        sigList = response_signature.split(';')

        # Apply implementation filter if set
        if implFilter is not None:
            sigList = [sig for i, sig in enumerate(sigList) if implFilter(i)]

        # Make sure lines have same dimensionality
        if dim is None:
            dim = len(sigList)
        elif dim != len(sigList):
            raise Exception("Invalid dimensionality")

        signature = []
        for response in sigList:
            if response in responseMap:
                ri = responseMap[response]
            else:
                ri = len(responseMap)
                responseMap[response] = ri
            signature.append(ri)      

        if stimulus_id_offset is None:
            stimulus_id_offset = stimulus_id
        if (stimulus_id - stimulus_id_offset) != len(responses):
            print("Something's wrong!")
            quit()

        responses.append(signature)

    # return responses, dim, responseMap
    return responses, responseMap


#
# _____________________________________________________________________________
#
def read_stimuli_from_file(filename):
    # To store the stimuli and parameters read
    stimuli = []
    parameters = []

    # Read file
    for line in open(filename):

        split = line.split(':')

        # Store stimulus
        stimulus = split[0].strip()
        stimuli.append(stimulus)

        if len(split) > 1:
            parameters.append(parseParameters(split[1]))
        else:
            parameters.append({})

    return stimuli, parameters


#
# _____________________________________________________________________________
#
def parseParameters(pars):
    if pars:
        split = [par.strip().split('=') for par in pars.split(';')]
        return { par[0].strip(): par[1].strip() for par in split }
    else:
        return {}


#
# _____________________________________________________________________________
#
def readServerList(filename):
    servers = []

    # Read server list file
    for line in open(filename):
        servers.append(line.strip())

    return servers


def create_fingerprinting_database(databaseFilename, stimuliFilename, responseFilename, serverListFilename=None, infoStr=""):
    # Open data base
    conn = sqlite3.connect(databaseFilename)
    sqliteCursor = conn.cursor()

    if infoStr:

        info = {}
        for token in infoStr.split(','):
            subtokens = token.split('=')            
            if len(subtokens) != 2:
                continue
            info[subtokens[0]] = subtokens[1]

        print('Info ({}) --> {}'.format(', '.join(['{} = {}'.format(k, v) \
                for k, v in info.iteritems()]), databaseFilename))

        writeInfo(sqliteCursor, info)

    if stimuliFilename:
        print('Stimuli ({}) --> {}'.format(stimuliFilename, databaseFilename))

        tStart = datetime.datetime.now()
        n = writeStimuli(sqliteCursor, stimuliFilename)
        tEnd = datetime.datetime.now()

        print('Writing stimuli: {:.1f} ops/s'. \
                format(float(n) / (tEnd - tStart).total_seconds()))

    if responseFilename:
        print('Responses ({}) --> {}'.format(stimuliFilename, databaseFilename))

        tStart = datetime.datetime.now()
        n = writeResponses(sqliteCursor, responseFilename)
        tEnd = datetime.datetime.now()

        print('Writing responses: {:.1f} ops/s'. \
                format(float(n) / (tEnd - tStart).total_seconds()))

    if serverListFilename:
        print('Server list ({}) --> {}'.format(serverListFilename, databaseFilename))

        n = writeServerList(sqliteCursor, serverListFilename)

        print('Writing server list: {} servers'.format(n))


    # Save (commit) the changes
    conn.commit()

    # We can also close the connection if we are done with it.
    # Just be sure any changes have been committed or they will be lost.
    conn.close()

#
# _____________________________________________________________________________
#
if __name__ == "__main__":
    main(sys.argv[1:])

