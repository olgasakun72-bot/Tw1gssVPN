cmake_minimum_required(VERSION 3.22.1)
project(tw1gss_mobile C)
add_library(tw1gss SHARED bridge.c ../../../../../shared/tw_proxy.c)
target_include_directories(tw1gss PRIVATE ../../../../../shared)
