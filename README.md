# Billy - Bulk ILL, Y'all!
## Description
A Python script that creates interlibrary loan (ILL) transactions in ILLiad or Alma from a file of citation data.

## Prerequisites
### Install required libraries
```python
python -m pip install -r requirements.txt
```
### APIs
To connect to the ILLiad API, ask your ILLiad administrator to create an API key for this project. You will also need the base URL for your ILLiad system. It will look similar to `https://your.illiad.edu/ILLiadWebPlatform`.

To connect to the ILLiad API, ask your Alma administrator to create an API key for this project. It will need read/write access to the Users area. You will also need the base URL for your ILLiad system. It will look similar to `https://api-na.hosted.exlibrisgroup.com/almaws/v1`.

### Config
Use `.env.example` to create `.env` in the project’s base directory (billy folder). 
- `ILLIAD_API_BASE`: your ILLiad API base URL
- `ILLIAD_API_KEY`: ILLiad API key
- `PICKUP_LOCATIONS_FILE`: Defaults to pickup_locations.yaml. See below for instructions on how to configure the file.
- `ALMA_ENABLED`: Set to `true` to use Alma functionality.
- `ALMA_API_BASE`: your Alma API base URL
- `ALMA_API_KEY`: Alma API key
- `DEFAULT_SYSTEM`: Choose `illiad` or `alma`. The other system can be selected per run. See below for more details.

### Pickup Locations

Pickup choices and their system-specific codes are configured in
`pickup_locations.yaml`. Each label is shown as a CLI choice, while `illiad` and
`alma` contain the respective API values. Use `null` for a system where a
location is unavailable; choosing it for that system will report a validation
error before making an API request. Set `PICKUP_LOCATIONS_FILE` in `.env` to use
a different config file. Relative paths are resolved from the project directory.

## Usage
```python
python src/billy.py you@university.edu file.csv -p "Pickup Location"
```
Use `--system alma` or `--system illiad` to choose one destination for a run;
the default is ILLiad unless `DEFAULT_SYSTEM` is set. For example:

```shell
python src/billy.py you@university.edu file.csv -p "Pickup Location" --system alma -t
```

Use `-t` to run the script in test mode. This will output a list of transactions and errors to review before submitting.

Use `--dev` to run the script in developer mode. This will output a list of transactions and errors without submitting, log only to the console, and give the output file a deterministic filename (for future testing).
Both test modes still check the user against the selected API.

## Alma notes
Work to integrate billy.py with Alma resource sharing request functionality is still in progress. See caveats below.

Alma integration should be tested against a non-production environment; its payload and response details are not fully verified. 

Alma user lookup uses the supplied email or campus ID as the
user identifier. Non-active accounts or expired accounts block processing.

## RIS files
RIS is a format for citation data used by many major databases and library applications. Place any RIS files you want to process in the 'data_files' folder. Properly formatted RIS files should be processed without any additional intervention.

## CSV files
Place any CSV files you want to process in the 'data_files' folder. (This folder also contains a CSV template and test file.) 

The file you use with this script must be a plaintext .csv file. It can include a combination of request formats. Each row must contain the required fields (*) as defined by the value in the 'Item Type' field. 

This file format matches the default output from Zotero. If you are using a different citation manager, you may need to do some pre-processing to get your citation data into the correct format.

### Book request fields
* Title *
* Author *
* Publication Year*
* Publisher
* ISBN

### Journal article request fields
* Title *
* Publication Title *
* Author *
* Publication Year *
* Volume
* Issue
* Pages
* DOI
* ISSN

### Book chapter request fields
* Title *
* Publication Title *
* Author *
* Publication Year *
* Pages
* ISBN

### Thesis request fields
* Title * 
* Author *
* Publication Year
* Publisher

### Conference paper request fields
* Title * 
* Author * 
* Conference Name * 
* Publication Year *
* Publisher
* Place

