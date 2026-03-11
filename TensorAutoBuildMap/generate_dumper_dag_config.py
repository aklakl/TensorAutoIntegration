import sys
import argparse

def parse_args():
    parser = argparse.ArgumentParser(description="Parse input argument")
    parser.add_argument('--bucket', type=str, default='autox-sanjose-mapping', help='s3 bucket name')
    parser.add_argument('--xray_filename', type=str, required=True, help='filename of xray file')
    parser.add_argument('--vehicle_id', type=str, default='pacifica-us-1x1', help='vehicle id')
    parser.add_argument('--num_parts', type=int, default=4, help='divide the data into parts and dump parallel')
    parser.add_argument('--gpu_ids', type=str, default='0,1,2,3', help='comma-separated gpu ids')
    parser.add_argument('--sensor_rig_filename', type=str, default='sensor_rig_pacifica-us-1x1-20240828-ecef.pb.txt', help='sensor rig filename on s3 bucket s3://autox-sanjose-mapping/sensor_rig/')
    parser.add_argument('--region', type=str, default='sanjose', help='region name')
    return parser.parse_args()

def generate_dumper_dag_config(bucket, region, date, trip_id, vehicle_id, num_parts,
                               gpu_ids, camera_names, camera_topics, sensor_rig_filename):
    dag_config = f"""
{{
    "arguments": {{
        "--camera_names": "{camera_names}",
        "--camera_topics": "{camera_topics}",
        "--dynamic_object_detection_model_config_path": "/usr/local/model/point_pillars_config.pb.txt",
        "--dynamic_object_detection_model_dir": "/usr/local/model/point_pillars_model",
        "--dynamic_object_detection_model_type": "PointPillar",
        "--ground_segmentation_model_config_path": "/usr/local/model/unet_ground_config.pb.txt",
        "--ground_segmentation_model_dir": "/usr/local/model/unet_ground_model",
        "--lidar_mapping_names": "hs_lidar128_nonlinear_intensity_mapping,hs_lidar128_nonlinear_intensity_mapping",
        "--lidar_names": "hs_lidar_left,hs_lidar_right",
        "--lidar_topics": "/xurban/sensor/lidar/left/PointCloudPack,/xurban/sensor/lidar/right/PointCloudPack",
        "--main_lidar_name": "hs_lidar_left",
        "--num_parts": {num_parts},
        "--gpu_ids": "{gpu_ids}"
    }},
    "data_type": "new-map",
    "date": "{date}",
    "debug_block_if_fail": false,
    "dumper_bin": "/usr/local/bin/mapreduce_dumper",
    "flags": [
        "--noenable_filter_dual_return",
        "--noenable_ground_segmentation",
        "--enable_dynamic_object_detection",
        "--dump_lidar_frame",
        "--dump_camera_frame",
        "--nodump_compensated_point_clouds",
        "--enable_multi_lidar_mapping",
        "--alsologtostderr"
    ],
    "rtk_key": "/{bucket}/raw/new_map/{vehicle_id}/{date}/{trip_id}.txt",
    "sensor_rig_key": "/{bucket}/sensor_rig/{sensor_rig_filename}",
    "time": "{trip_id}",
    "trip_id": "{trip_id}-{region}-{vehicle_id}-new-map",
    "vehicle_id": "{vehicle_id}",
    "xray_key": "/{bucket}/raw/new_map/{vehicle_id}/{date}/{trip_id}.xray"
}}"""

    return dag_config


if __name__ == '__main__':

    args = parse_args()
    vehicle_id = args.vehicle_id
    xray_filename = args.xray_filename
    bucket = args.bucket
    region = args.region
    num_parts = args.num_parts
    gpu_ids = args.gpu_ids
    sensor_rig_filename = args.sensor_rig_filename

    trip_id = xray_filename.replace(".xray", "")
    tokens = trip_id.split('-')
    date = tokens[0] + tokens[1] + tokens[2]

    camera_names = ['blindspot_0_fisheye',
                    'blindspot_90_fisheye',
                    'blindspot_180_fisheye',
                    'blindspot_270_fisheye',
                    'left_0_d_6mm',
                    'left_0_n_12mm',
                    'left_0_n_6mm',
                    'left_225_n_6mm',
                    'left_270_n_6mm',
                    'left_315_d_6mm',
                    'left_315_n_6mm',
                    'right_0_n_12mm',
                    'right_135_n_6mm',
                    'right_45_d_6mm',
                    'right_45_n_6mm',
                    'right_90_n_6mm']

    camera_topics = [f"/xurban/sensor/camera/{camera_name}/image/compressed" for camera_name in camera_names]

    dag_config = generate_dumper_dag_config(bucket, region, date, trip_id, vehicle_id, num_parts, gpu_ids, ",".join(camera_names), ",".join(camera_topics), sensor_rig_filename)
    print(dag_config)
